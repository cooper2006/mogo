"""Idempotent Kernel Event inbox and UI projection journal."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from dataclasses import dataclass
from typing import Any, Mapping

from pymongo import UpdateOne

from app.dsh_runtime.contracts import KernelEventEnvelope

from .projection import KernelEventProjector
from .persistence_retry import retry_persistence


@dataclass(frozen=True)
class KernelEventWrite:
    event: KernelEventEnvelope
    projected: dict[str, Any] | None


class KernelEventRepository:
    INBOX = "kernel_event_inbox"
    PROJECTIONS = "kernel_event_projections"

    def __init__(self, db: Any, projector: KernelEventProjector | None = None) -> None:
        self._inbox = db[self.INBOX]
        self._projections = db[self.PROJECTIONS]
        self._projector = projector or KernelEventProjector()

    async def ensure_indexes(self) -> None:
        await self._inbox.create_index([("kernel_session_id", 1), ("cursor", 1)], unique=True)
        await self._inbox.create_index("event_id", unique=True)
        await self._projections.create_index("event_id", unique=True)
        await self._projections.create_index(
            [("tenant_id", 1), ("user_id", 1), ("message_id", 1), ("stream_seq", 1)]
        )
        # T3: the durable execution-replay query filters tenant_id + message_id
        # and ranges stream_seq, leaving user_id unconstrained — the
        # pre-existing four-field index above cannot serve it.
        await self._projections.create_index(
            [("tenant_id", 1), ("message_id", 1), ("stream_seq", 1)],
            name="durable_projection_message_stream",
        )

    async def unpersisted_turn(self, snapshot, session, run, tenant):
        from app.dsh_runtime.steering.recovery import unpersisted
        return await unpersisted(snapshot, self._inbox, session, run, tenant)

    async def latest_native_cursor(self, session_id: str) -> int:
        """Exclude synthetic failures when restoring a Runtime Host cursor."""
        row = await self._inbox.find_one(
            {"kernel_session_id": session_id, "kernel_event.type": {"$ne": "runtime.failed"}},
            {"cursor": 1},
            sort=[("cursor", -1)],
        )
        return int(row["cursor"]) if row is not None else 0

    async def ingest(
        self,
        event: KernelEventEnvelope,
        *,
        tenant_id: str,
        user_id: str,
        conversation_id: str,
        message_id: str,
    ) -> dict[str, Any] | None:
        projected = self.project(event, message_id=message_id)
        await self.persist_batch(
            [KernelEventWrite(event=event, projected=projected)],
            tenant_id=tenant_id,
            user_id=user_id,
            conversation_id=conversation_id,
            message_id=message_id,
        )
        return projected

    def project(
        self,
        event: KernelEventEnvelope,
        *,
        message_id: str,
        tool_presentations: Mapping[str, Mapping[str, Any]] | None = None,
        assistant_kind: str | None = None,
    ) -> dict[str, Any] | None:
        return self._projector.project(
            event,
            message_id=message_id,
            tool_presentations=tool_presentations,
            assistant_kind=assistant_kind,
        )

    async def persist_batch(
        self,
        writes: list[KernelEventWrite],
        *,
        tenant_id: str,
        user_id: str,
        conversation_id: str,
        message_id: str,
    ) -> None:
        if not writes:
            return
        now = datetime.now(tz=timezone.utc)
        inbox_ops: list[UpdateOne] = []
        projection_ops: list[UpdateOne] = []
        for write in writes:
            event = write.event
            inbox = {
                "event_id": event.event_id,
                "kernel_session_id": event.session_id,
                "runtime_id": event.runtime_id,
                "profile_version": event.profile_version,
                "cursor": event.cursor,
                "tenant_id": tenant_id,
                "user_id": user_id,
                "conversation_id": conversation_id,
                "message_id": message_id,
                "kernel_event": event.model_dump(mode="json"),
                "received_at": now,
            }
            inbox_ops.append(UpdateOne({"kernel_session_id": event.session_id, "cursor": event.cursor}, {"$setOnInsert": inbox}, upsert=True))
            if write.projected is not None:
                row = {
                    **write.projected,
                    "tenant_id": tenant_id,
                    "user_id": user_id,
                    "conversation_id": conversation_id,
                    "message_id": message_id,
                    "kernel_session_id": event.session_id,
                    "created_at": now,
                }
                projection_ops.append(
                    UpdateOne({"event_id": row["event_id"]}, {"$setOnInsert": row}, upsert=True)
                )
        async def persist() -> None:
            operations = [self._inbox.bulk_write(inbox_ops, ordered=True)]
            if projection_ops:
                operations.append(self._projections.bulk_write(projection_ops, ordered=True))
            # A retry may observe that one collection already committed. Every
            # operation uses $setOnInsert and a stable event_id, so replaying
            # the complete batch safely fills only the missing half.
            await asyncio.gather(*operations)

        await retry_persistence(
            persist,
            stage="kernel_event_batch",
            context={
                "tenant_id": tenant_id,
                "user_id": user_id,
                "conversation_id": conversation_id,
                "message_id": message_id,
                "batch_size": len(writes),
                "first_cursor": min(write.event.cursor for write in writes),
                "last_cursor": max(write.event.cursor for write in writes),
            },
        )

    async def persist_projections(
        self,
        rows: list[dict[str, Any]],
        *,
        tenant_id: str,
        user_id: str,
        conversation_id: str,
        message_id: str,
        kernel_session_id: str,
    ) -> None:
        """Persist ASKAI-owned side-band V3 rows without forging kernel events."""

        if not rows:
            return
        now = datetime.now(tz=timezone.utc)
        operations: list[UpdateOne] = []
        for projected in rows:
            row = {
                **dict(projected),
                "tenant_id": tenant_id,
                "user_id": user_id,
                "conversation_id": conversation_id,
                "message_id": message_id,
                "kernel_session_id": kernel_session_id,
                "created_at": now,
            }
            operations.append(
                UpdateOne({"event_id": row["event_id"]}, {"$setOnInsert": row}, upsert=True)
            )
        async def persist() -> None:
            await self._projections.bulk_write(operations, ordered=True)

        await retry_persistence(
            persist,
            stage="side_band_projection_batch",
            context={
                "tenant_id": tenant_id,
                "user_id": user_id,
                "conversation_id": conversation_id,
                "message_id": message_id,
                "kernel_session_id": kernel_session_id,
                "batch_size": len(rows),
            },
        )

    async def list_for_message(
        self,
        message_id: str,
        *,
        tenant_id: str,
        user_id: str,
        after_cursor: int = 0,
        limit: int | None = None,
        initiator: bool = False,
    ) -> list[dict[str, Any]]:
        # P3 session_live：事件在写入时归因到 run 作者，但会话内任一成员
        # 都可读（session-sharing 语义），故过滤不含 user_id；user_id 保留在
        # 签名里仅作调用方形状兼容（同 himovo 注释）。
        result: list[dict[str, Any]] = []
        cursor = self._projections.find(
            {
                "message_id": message_id,
                "tenant_id": tenant_id,
                "stream_seq": {"$gt": max(0, int(after_cursor))},
            },
            {"_id": 0, "tenant_id": 0, "user_id": 0, "conversation_id": 0, "message_id": 0, "kernel_session_id": 0, "created_at": 0},
        ).sort("stream_seq", 1)
        if limit is not None:
            cursor = cursor.limit(max(0, int(limit)))
        async for row in cursor:
            result.append(row)
        from app.dsh_runtime.steering.projection import snapshot_rows
        return snapshot_rows(result, initiator)

    async def all_for_message(self, message_id: str, *, tenant_id: str, user_id: str) -> list[dict[str, Any]]:
        return await self.list_for_message(message_id, tenant_id=tenant_id, user_id=user_id, after_cursor=0)

    async def reserve_stream_ordinals(self, message_id: str, span: int = 1) -> list[int]:
        """Reserve durable per-message stream ordinals for a late kernel row.

        Used by the failure path after a turn channel has been closed: the
        row still needs ordinals drawn from the same durable sequence as the
        persisted projections. At that point the channel is gone and no other
        writer targets the message, so reading the current head and advancing
        is safe. The max-plus-one rule mirrors terminal_projection.
        """
        width = max(1, int(span))
        cursor = self._projections.find(
            {"message_id": message_id}, {"_id": 0, "stream_seq": 1}
        ).sort("stream_seq", -1).limit(1)
        head = 0
        async for row in cursor:
            head = int(row.get("stream_seq") or 0)
        return list(range(head + 1, head + 1 + width))
