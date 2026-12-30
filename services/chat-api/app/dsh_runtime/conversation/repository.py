"""Minimal Conversation projection independent from the legacy Agent runtime."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.core.ids import is_valid_backend_id, to_backend_id
from app.dsh_runtime.conversation.sequence_allocator import reserve_message_sequence
from app.infrastructure.observability.config import log_print
from app.migrations.sequence_index import (
    MESSAGE_SEQ_INDEX_FILTER,
    MESSAGE_SEQ_INDEX_KEYS,
    UNIQUE_MESSAGE_SEQ_INDEX_NAME,
)
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, OperationFailure


class UserMessageIdConflict(RuntimeError):
    """The client-supplied user message id is already taken.

    Plan todo 4: a client id is an *identity claim*, so ANY existing row
    carrying it - same scope or not - is a stable, non-500 conflict. A
    collision on a SERVER-minted id keeps the repository's idempotent
    re-delivery return; only ``client_supplied_id=True`` rejects it.
    """

    code = "user_message_id_conflict"

    def __init__(self, *, conversation_id: str, message_id: str) -> None:
        self.conversation_id = conversation_id
        self.message_id = message_id
        super().__init__(
            f"user message id {message_id!r} already exists in chat_messages;"
            " supply a fresh turn identity"
        )


class MessageSequenceConflict(RuntimeError):
    """A concurrent append won the conversation sequence reservation."""

    code = "message_sequence_conflict"

    def __init__(
        self, *, conversation_id: str, seq: int | None = None, message_id: str | None = None
    ) -> None:
        self.conversation_id = conversation_id
        self.seq = seq
        self.message_id = message_id
        super().__init__("message sequence was allocated by another append; retry with a fresh turn")


class ConversationRepository:
    def __init__(self, db: Any) -> None:
        self._sessions = db.chat_sessions
        self._messages = db.chat_messages

    async def ensure_indexes(self) -> None:
        await self._messages.create_index(
            "message_id",
            unique=True,
            partialFilterExpression={"message_id": {"$type": "string"}},
            name="unique_string_message_id",
        )
        await self._messages.create_index(
            [("tenant_id", 1), ("user_id", 1), ("session_id", 1), ("seq", 1)],
        )
        # D7 审计修复：会话范围的消息读取按 (tenant_id, session_id) 过滤并按
        # seq 升序。上面那个四字段索引把 user_id 夹在 session_id 之前，无法为
        # 该读取路径提供有序扫描，只能在内存里排序。补一个会话范围索引。
        await self._messages.create_index(
            [("tenant_id", 1), ("session_id", 1), ("seq", 1)],
            name="tenant_session_seq",
        )
        # 序号唯一性安全网。写入侧用 chat_sessions.next_message_seq 的原子
        # $inc 分配，理论上不会重复；但一旦出现重复（例如历史数据被手工改写），
        # 读侧按 seq 升序会拿到不确定顺序的消息。这里用 partialFilterExpression
        # 只约束格式合法的行（hex32 迁移后 session_id 是字符串），并把创建失败
        # 降级为「响亮告警」而不是让整个 chat-api 起不来：修复手段是
        # ``python -m app.migrations.sequence_repair``（维护窗口内执行）。
        try:
            await self._messages.create_index(
                MESSAGE_SEQ_INDEX_KEYS,
                unique=True,
                partialFilterExpression=MESSAGE_SEQ_INDEX_FILTER,
                name=UNIQUE_MESSAGE_SEQ_INDEX_NAME,
            )
        except OperationFailure as exc:
            log_print(
                f"[conversation] 无法创建唯一序号索引 {UNIQUE_MESSAGE_SEQ_INDEX_NAME}: {exc}；"
                "重复序号请在维护窗口执行 app.migrations.sequence_repair 修复",
                flush=True,
            )

    async def create(self, *, tenant_id: str, user_id: str, title: str, project_id: str = "default") -> dict[str, Any]:  # default-tenant-exempt: project id fallback, not a tenant key
        now = datetime.now(tz=timezone.utc)
        document = {
            "user_id": user_id,
            "tenant_id": tenant_id,
            "title": (title.strip() or "New Chat")[:160],
            "project_id": project_id,
            "created_at": now,
            "updated_at": now,
            "last_message_at": None,
            "last_message_preview": None,
            "message_count": 0,
            "next_message_seq": 0,
            "runtime_owner": "dsh",
        }
        result = await self._sessions.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    async def delete_if_empty(self, conversation_id: str, *, tenant_id: str, user_id: str) -> None:
        if not is_valid_backend_id(conversation_id):
            return
        await self._sessions.delete_one(
            {
                "_id": to_backend_id(conversation_id),
                "tenant_id": tenant_id,
                "user_id": user_id,
                "message_count": 0,
            }
        )

    async def owned(self, conversation_id: str, *, tenant_id: str, user_id: str) -> dict[str, Any]:
        if not is_valid_backend_id(conversation_id):
            raise LookupError("conversation_not_found")
        row = await self._sessions.find_one(
            {"_id": to_backend_id(conversation_id), "tenant_id": tenant_id, "user_id": user_id}
        )
        if row is None:
            raise LookupError("conversation_not_found")
        return row

    async def message(self, message_id: str, *, tenant_id: str, user_id: str) -> dict[str, Any] | None:
        # Session-scoped read: message ids are globally unique strings (the
        # unique_string_message_id index proves it), so only the tenant scopes
        # the read. user_id stays in the signature for call-shape
        # compatibility with the existing runtime callers.
        return await self._messages.find_one(
            {"message_id": message_id, "tenant_id": tenant_id}
        )

    async def recent_reference(self, *, tenant_id: str, conversation_id: str, before_message_id: str):
        scope = {"tenant_id": tenant_id, "session_id": to_backend_id(conversation_id)}
        current = await self._messages.find_one({**scope, "message_id": before_message_id}, {"seq": 1})
        if not current or not current.get("seq"):
            raise LookupError("Conversation recovery boundary unavailable")
        # pg_compat 的 find() 只收 filter/projection，排序与限量走游标方法。
        cursor = self._messages.find(
            {**scope, "seq": {"$lt": current["seq"]}, "role": {"$in": ["user", "assistant"]}},
            {"role": 1, "content": 1, "steerings": 1, "_id": 0},
        ).sort("seq", -1).limit(48)
        rows = await cursor.to_list(length=48)
        if len(rows) < 48:
            from .side_reference import append_parent_reference
            await append_parent_reference(
                self._sessions, self._messages, tenant_id, to_backend_id(conversation_id), rows,
            )
        return rows
    async def backfill_message_sequences(self, tenant_id: str, session_id: str) -> int:
        """Persist session ``seq`` ordinals onto historical unsequenced rows.

        ALL-OR-NOTHING PER SESSION: a cheap read-only pre-check counts the
        session's sequenced rows through the pre-existing unique
        seq index and the backfill runs ONLY when that count is zero AND
        unsequenced rows exist. A MIXED session is therefore left completely
        untouched (the endpoint serves it through the degrade path instead).
        Values are computed in ``(created_at asc, _id asc)`` order from the
        session's monotonic ``next_message_seq`` counter (never rewound) and
        written as SEPARATE single-document updates that only ever match a
        row whose ``seq`` is still absent - so two concurrent backfills can
        never assign the same ordinal. Returns the number of rows written.
        """
        if not is_valid_backend_id(session_id):
            return 0
        session_key = to_backend_id(session_id)
        scope = {"tenant_id": tenant_id, "session_id": session_key}
        sequenced = await self._messages.count_documents({**scope, "seq": {"$gte": 0}})
        if sequenced:
            return 0
        pending = await self._messages.find(
            {**scope, "seq": None}, sort=[("created_at", 1), ("_id", 1)]
        ).to_list(length=100000)  # shortcut: single backfill caps at 100k unsequenced rows
        if not pending:
            return 0
        assigned = 0
        for row in pending:
            # The same $max floor as append_message: a legacy writer that
            # advanced seq without advancing the counter cannot rewind it.
            session = await self._sessions.find_one_and_update(
                {"_id": session_key, "tenant_id": tenant_id},
                [
                    {
                        "$set": {
                            "next_message_seq": {
                                "$max": [
                                    {"$add": [{"$ifNull": ["$next_message_seq", 0]}, 1]},
                                    1,
                                ]
                            }
                        }
                    }
                ],
                return_document=ReturnDocument.AFTER,
            )
            if session is None:
                raise LookupError("conversation_not_found")
            seq = int(session.get("next_message_seq") or 1)
            result = await self._messages.update_one(
                {**scope, "_id": row["_id"], "seq": None},
                {"$set": {"seq": seq}},
            )
            assigned += int(result.modified_count)
        return assigned

    async def append_message(
        self,
        *,
        conversation_id: str,
        tenant_id: str,
        user_id: str,
        role: str,
        content: str,
        message_id: str,
        images: list[dict[str, Any]] | None = None,
        documents: list[dict[str, Any]] | None = None,
        knowledge_references: list[dict[str, Any]] | None = None,
        execution_events: list[dict[str, Any]] | None = None,
        desktop_run: bool = False,
        client_supplied_id: bool = False,
    ) -> dict[str, Any]:
        existing = await self._messages.find_one({"message_id": message_id})
        if existing is not None:
            if client_supplied_id:
                # 客户端 X-User-Message-Id 是身份声明：只要已存在同名行就是冲突
                # （同作用域也不行），绝不静默返回既有行。
                raise UserMessageIdConflict(
                    conversation_id=conversation_id, message_id=message_id
                )
            if (
                str(existing.get("tenant_id")) != tenant_id
                or str(existing.get("user_id")) != user_id
                or str(existing.get("session_id")) != conversation_id
            ):
                raise ValueError("message id belongs to another Conversation")
            return existing
        session_oid = to_backend_id(conversation_id)
        # Session-scoped lookup: {_id, tenant_id} only, so a participant may
        # append. The caller layer admits members; user_id stays the author.
        # The allocator floors the counter against legacy message rows before
        # reserving the next sequence number.
        max_seq_row = await self._messages.find_one(
            {"tenant_id": tenant_id, "session_id": session_oid},
            sort=[("seq", -1)],
        )
        max_seq = int((max_seq_row or {}).get("seq") or 0)
        session = await reserve_message_sequence(
            self._sessions,
            {"_id": session_oid, "tenant_id": tenant_id},
            max_seq,
        )
        if session is None:
            raise LookupError("conversation_not_found")
        now = datetime.now(tz=timezone.utc)
        document = {
            "session_id": session["_id"],
            "user_id": user_id,
            "tenant_id": tenant_id,
            "seq": int(session.get("next_message_seq") or 1),
            "role": role,
            "content": content,
            "images": list(images or []),
            "documents": list(documents or []),
            "knowledge_references": list(knowledge_references or []),
            "message_id": message_id,
            "execution_events": list(execution_events or []),
            "created_at": now,
            "runtime_owner": "dsh",
            **({"execution_location": "desktop"} if desktop_run else {}),
        }
        try:
            await self._messages.insert_one(document)
        except DuplicateKeyError:
            existing = await self._messages.find_one({"message_id": message_id})
            if existing is not None:
                if client_supplied_id:
                    raise UserMessageIdConflict(
                        conversation_id=conversation_id, message_id=message_id
                    ) from None
                return existing
            raise MessageSequenceConflict(
                conversation_id=conversation_id,
                message_id=message_id,
                seq=int(document["seq"]),
            ) from None
        await self._sessions.update_one(
            {"_id": session["_id"], "tenant_id": tenant_id},
            {
                "$set": {
                    "updated_at": now,
                    "last_message_at": now,
                    "last_message_preview": content[:200],
                },
                "$inc": {"message_count": 1},
            },
        )
        return document

    async def list_messages(
        self,
        tenant_id: str,
        conversation_id: str,
        after_seq: int | None = None,
    ) -> list[dict[str, Any]]:
        """Tenant-scoped ordered message read for the session live projection.

        P3 session_live：按 ``seq`` 升序返回会话消息，供 ``revision_digest``
        与帧渲染消费；``after_seq`` 支持增量续读。himovo 用 ``main_id``，
        本地已迁移 ``tenant_id``。
        """
        if not is_valid_backend_id(conversation_id):
            raise LookupError("conversation_not_found")
        query: dict[str, Any] = {
            "tenant_id": tenant_id,
            "session_id": to_backend_id(conversation_id),
        }
        if after_seq is not None:
            query["seq"] = {"$gt": after_seq}
        # 排序走游标 ``sort()``：pg_compat 的 ``find()`` 只收 filter/projection，
        # 传 ``sort=`` 会抛 TypeError（实测 2026-12-05 会话实时流零帧，
        # 日志每 3 分钟 48 次 ``find() got an unexpected keyword argument 'sort'``）。
        cursor = self._messages.find(query).sort("seq", 1)
        return await cursor.to_list(length=10000)  # shortcut: single session live read caps at 10k messages

    async def update_assistant_projection(
        self,
        *,
        message_id: str,
        tenant_id: str,
        user_id: str,
        content: str,
        documents: list[dict[str, Any]] | None = None,
        execution_events: list[dict[str, Any]],
        evidence_bundles: list[dict[str, Any]] | None = None,
        desktop_revision: int | None = None,
    ) -> None:
        from app.dsh_runtime.steering.projection import archive, private_drafts
        history, steerings = archive(execution_events)
        update = {"content": content, "execution_events": history}
        if history is not execution_events:
            update["steering_drafts"] = private_drafts(execution_events)
        if steerings:
            update["steerings"] = steerings
        if documents is not None:
            update["documents"] = list(documents)
        if evidence_bundles is not None:
            update["evidence_bundles"] = list(evidence_bundles)
        if desktop_revision is not None:
            scope = {"message_id": message_id, "tenant_id": tenant_id,
                     "execution_events.type": {"$nin": ["run.completed", "run.failed", "run.cancelled"]}}
            if desktop_revision == 0:
                scope["$or"] = [{"desktop_revision": {"$exists": False}}, {"desktop_revision": 0}]
            else:
                scope["desktop_revision"] = desktop_revision
            result = await self._messages.update_one(scope, {"$set": update, "$inc": {"desktop_revision": 1}})
            if not result.matched_count:
                raise ValueError("desktop_projection_changed")
            return
        from app.dsh_runtime.projected_documents import update_projection
        result = await update_projection(self._messages,
            # Session-scoped: the finalizer may call with the binding subject,
            # which can differ from the message's author.
            {"message_id": message_id, "tenant_id": tenant_id},
            update,
        )
        if result.matched_count == 0:
            raise LookupError("assistant_message_not_found")

    async def ensure_assistant_terminal(self, *, message_id: str, tenant_id: str, status: str) -> None:
        """Idempotently project a terminal run.* event onto the assistant message.

        ``turn_finalization`` calls this through ``getattr`` as an optional
        capability; without it a restarted/stalled run's durable terminal
        state is never written back to the assistant row (binding stays
        ``running`` even though the event stream completed).

        A turn that never produced an assistant row (admission denied after the
        claim, rolled-back claim) has no projection target: the binding
        transition is its durable terminal record, so this is a no-op. Raising
        here turned the binding into a permanently un-finalizable one, which
        failed every later ``prepare_turn`` on the same conversation.
        """
        from .terminal_projection import with_terminal

        row = await self._messages.find_one({"message_id": message_id, "tenant_id": tenant_id})
        if row is None:
            return
        events = list(row.get("execution_events") or [])
        completed = with_terminal(message_id, status, events)
        if completed is not events:
            await self._messages.update_one(
                {"_id": row["_id"], "tenant_id": tenant_id},
                {"$set": {"execution_events": completed}},
            )

    async def mark_active_run(
        self,
        *,
        conversation_id: str,
        tenant_id: str,
        user_id: str,
        message_id: str,
        run_id: str,
    ) -> None:
        result = await self._sessions.update_one(
            # Session-scoped: a participant may start a run. The caller's
            # user_id IS the run's initiator (todo 14): recorded in the
            # active_run so cancel/approve can bind to it; a legacy row
            # without the field means "unknown" and fails closed.
            {"_id": to_backend_id(conversation_id), "tenant_id": tenant_id},
            {"$set": {
                "active_run": {
                    "run_id": run_id,
                    "message_id": message_id,
                    "initiator_user_id": user_id,
                    "source": "dsh",
                    "status": "running",
                    "started_at": datetime.now(tz=timezone.utc),
                },
                "updated_at": datetime.now(tz=timezone.utc),
            }},
        )
        if result.matched_count == 0:
            raise LookupError("conversation_not_found")

    async def clear_active_run(
        self,
        *,
        conversation_id: str,
        tenant_id: str,
        user_id: str,
        message_id: str,
    ) -> None:
        if not is_valid_backend_id(conversation_id):
            return
        await self._sessions.update_one(
            {
                "_id": to_backend_id(conversation_id),
                "tenant_id": tenant_id,
                "active_run.message_id": message_id,
            },
            {"$unset": {"active_run": ""}, "$set": {"updated_at": datetime.now(tz=timezone.utc)}},
        )

    async def set_pending_approval_count(
        self, *, conversation_id: str, tenant_id: str, user_id: str, count: int,
        message_id: str | None = None,
    ) -> None:
        if not is_valid_backend_id(conversation_id):
            return
        await self._sessions.update_one(
            {"_id": to_backend_id(conversation_id), "tenant_id": tenant_id,
             **({"active_run.message_id": message_id} if message_id else {})},
            {"$set": {"pending_approval_count": max(0, int(count)), "updated_at": datetime.now(tz=timezone.utc)}},
        )

    async def suspend_active_run(
        self,
        *,
        conversation_id: str,
        tenant_id: str,
        user_id: str,
        message_id: str,
        intervention: dict[str, Any],
    ) -> None:
        if not is_valid_backend_id(conversation_id):
            return
        await self._sessions.update_one(
            {
                # Session-scoped: any member's finalizer may suspend the claim.
                # No user_id filter -- a suspended run stays attributable to
                # its recorded initiator (todo 14) regardless of who finalizes.
                "_id": to_backend_id(conversation_id),
                "tenant_id": tenant_id,
                "active_run.message_id": message_id,
            },
            {"$set": {
                "active_run.status": "suspended",
                "active_run.suspension_id": str(intervention.get("suspension_id") or ""),
                "active_run.node_id": str(intervention.get("node_id") or ""),
                "active_run.reason": str(intervention.get("reason") or ""),
                "updated_at": datetime.now(tz=timezone.utc),
            }},
        )
