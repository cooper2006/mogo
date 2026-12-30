"""Durable terminal-event recovery for DSH turns."""

from __future__ import annotations
from datetime import datetime, timedelta, timezone
from app.infrastructure.observability.config import log_print

from typing import Any

from app.dsh_runtime.bindings import KernelBindingRepository
from app.dsh_runtime.conversation import ConversationRepository
from app.dsh_runtime.errors import DshNotFoundError, DshSessionMissingError
from app.dsh_runtime.event_mapper import DshEventMapper
from app.dsh_runtime.events import KernelEventRepository, KernelEventWrite
from app.dsh_runtime.events.persistence_retry import retry_persistence
from app.dsh_runtime.events.authoritative_delivery import (
    AuthoritativeDeliveryGuard,
    DeliveryStore,
)
from app.dsh_runtime.events.tool_presentation import tool_presentations
from app.dsh_runtime.gateway import DshAgentKernelGateway
from app.dsh_runtime.plugin_command_recovery import recover_plugin_command_terminal
from app.dsh_runtime.profile.service import RuntimeProfilePublisher
from app.dsh_runtime.runtime_coordinator import RuntimeCoordinator
from app.dsh_runtime.turn_finalization import TurnAssistantProjection, TurnStateFinalizer
from app.dsh_runtime.turn_reply_buffer import classified_turn_events


async def _aiter(items):
    for item in items:
        yield item


class TurnTerminalRecovery:
    """Reconcile product state only from authoritative persisted terminal events."""

    def __init__(
        self,
        *,
        gateway: DshAgentKernelGateway,
        conversations: ConversationRepository,
        bindings: KernelBindingRepository,
        events: KernelEventRepository,
        profiles: RuntimeProfilePublisher,
        authoritative_deliveries: DeliveryStore | None = None,
    ) -> None:
        self._gateway = gateway
        self._conversations = conversations
        self._bindings = bindings
        self._events = events
        self._profiles = profiles
        self._authoritative_deliveries = authoritative_deliveries
        self._finalizer = TurnStateFinalizer(bindings, conversations)
        # 上游把 events 传给 RuntimeCoordinator 仅用于重建时的 cursor floor 优化；
        # HEAD 的 RuntimeCoordinator（主 agent 负责）尚无 events 形参，且其上游签名为可选，
        # 故这里省略以保持与当前/上游两种签名兼容。self._events 仍直接用于孤儿回收。
        self._coordinator = RuntimeCoordinator(gateway, bindings)

    async def ingest_once(self, *, binding: dict[str, Any], message_id: str) -> bool:
        from .steering.recovery import classify, read_turn
        from .steering.contracts import enabled
        steering = enabled()
        native_events = (await read_turn(self._gateway, self._events, binding, message_id) if steering
                         else await self._gateway.events_once(
                             str(binding["kernel_session_id"]), int(binding.get("event_cursor") or 0)))
        writes: list[KernelEventWrite] = []
        profile = await self._profiles.get(str(binding["profile_version"]))
        tool_ui = tool_presentations(profile)
        delivery_guard = AuthoritativeDeliveryGuard(
            store=self._authoritative_deliveries,
            tool_presentations=tool_ui,
            tenant_id=str(binding["tenant_id"]),
            user_id=str(binding["user_id"]),
            message_id=message_id,
        )
        if steering:
            prior = []
            if native_events and int(binding.get("event_cursor") or 0) and isinstance(self._events, KernelEventRepository):
                prior = await self._events.all_for_message(
                    message_id, tenant_id=str(binding["tenant_id"]), user_id=str(binding["user_id"]),
                )
            classified = await classify(native_events, prior, delivery_guard)
        else:
            # G3 (2026-11-16, 060): classify replies with the SAME classifier the
            # live turn_runner path uses, so a recovered mid-turn text reply is
            # stored as ``commentary`` rather than leaking into ``final_answer``
            # (``_assistant_text`` only collects final answers). Envelopes
            # persisted before this fix carry no kind; the projector defaults
            # them to ``final_answer`` (OQ5=A).
            classified = [
                pair async for pair in classified_turn_events(_aiter(native_events), 0)
            ]
        for event, kind in classified:
            projected = self._events.project(
                event, message_id=message_id, tool_presentations=tool_ui,
                # mogo: pass the classifier's kind explicitly (even ``None``) so
                # recovery projects with exactly the live path's assistant_kind.
                assistant_kind=kind,
            )
            projected = await delivery_guard.apply(event, projected)
            writes.append(KernelEventWrite(event=event, projected=projected))
        if writes:
            await self._events.persist_batch(
                writes,
                tenant_id=str(binding["tenant_id"]),
                user_id=str(binding["user_id"]),
                conversation_id=str(binding["conversation_id"]),
                message_id=message_id,
            )
            cursor = max(write.event.cursor for write in writes)

            async def advance_cursor() -> None:
                await self._bindings.advance_cursor(str(binding["binding_id"]), cursor)

            await retry_persistence(
                advance_cursor,
                stage="kernel_event_recovery_cursor",
                context={
                    "binding_id": str(binding["binding_id"]),
                    "tenant_id": str(binding["tenant_id"]),
                    "user_id": str(binding["user_id"]),
                    "message_id": message_id,
                    "cursor": cursor,
                },
            )
        finalized = await self.finalize_persisted_terminal(binding=binding, message_id=message_id)
        if not finalized:
            rebuilt = await recover_plugin_command_terminal(
                gateway=self._gateway, events=self._events,
                binding=binding, message_id=message_id,
            )
            if rebuilt:
                finalized = await self.finalize_persisted_terminal(binding=binding, message_id=message_id)
        return finalized

    async def finalize_persisted_terminal(
        self, *, binding: dict[str, Any], message_id: str
    ) -> bool:
        rows = await self._events.all_for_message(
            message_id,
            tenant_id=str(binding["tenant_id"]),
            user_id=str(binding["user_id"]),
        )
        terminal = next(
            (
                row
                for row in reversed(rows)
                if row.get("type") in {"run.completed", "run.failed", "run.cancelled"}
            ),
            None,
        )
        if terminal is None:
            return False

        terminal_status = str(terminal["type"]).removeprefix("run.")
        browser_intervention = self._browser_intervention(rows)
        await self._finalizer.finalize(
            binding=binding,
            message_id=message_id,
            status=terminal_status,
            clear_conversation=not (
                terminal_status == "completed" and browser_intervention is not None
            ),
            intervention=browser_intervention,
            assistant=TurnAssistantProjection(
                content=self._assistant_text(rows),
                execution_events=self._compact_history_events(rows),
            ),
        )
        return True

    async def reconcile_all_active_claims(self) -> int:
        """Sweep every running durable claim after a process restart.

        The sweep predicate is exactly ``{"current": true,
        "active_turn.claim_state": "running", "active_turn.status":
        "running"}``: ``status`` is required alongside ``claim_state``
        because ``finish_turn()`` filters on ``active_turn.status``, so a
        claim_state-only predicate would re-sweep historical bindings. Each
        claim is rehydrated through ``RuntimeCoordinator.restore()`` BEFORE
        ``ingest_once()`` — the in-process session registry starts empty, so
        ingest-first would raise ``DshNotFoundError`` for every claim.
        Returns the number of claims that reached a terminal state.
        """
        return await self._reconcile_claims(conversation_id=None)

    async def reconcile_session_claims(self, conversation_id: str) -> int:
        """Converge one session's running claims without waiting for restart."""
        return await self._reconcile_claims(conversation_id=conversation_id)

    async def _reconcile_claims(self, *, conversation_id: str | None) -> int:
        finalized = 0
        for binding in await self._running_claims(conversation_id=conversation_id):
            if await self._reconcile_claim(binding):
                finalized += 1
        return finalized

    async def _running_claims(
        self, *, conversation_id: str | None
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {
            "current": True,
            "active_turn.claim_state": "running",
            "active_turn.status": "running",
        }
        if conversation_id:
            query["conversation_id"] = conversation_id
        collection = self._bindings._collection
        return [row async for row in collection.find(query)]

    async def _reconcile_claim(self, binding: dict[str, Any]) -> bool:
        message_id = str((binding.get("active_turn") or {}).get("message_id") or "")
        try:
            binding = await self._coordinator.restore(binding)
        except DshSessionMissingError:
            if not message_id:
                return False
            try:
                return await self._finalize_orphaned_claim(binding, message_id)
            except Exception:
                return False
        except Exception:
            # Process-local miss or transport/timeout: retry next sweep pass,
            # never finalize on an unproven session.
            return False
        if not message_id:
            return False
        try:
            return await self.ingest_once(binding=binding, message_id=message_id)
        except DshNotFoundError:
            # The host definitively reports no such session AFTER a
            # successful restore: the claim is orphaned and finalization is
            # the only way a restart avoids a permanent 409.
            try:
                return await self._finalize_orphaned_claim(binding, message_id)
            except Exception:
                return False
        except Exception:
            return False

    async def _finalize_orphaned_claim(
        self, binding: dict[str, Any], message_id: str
    ) -> bool:
        tenant_id = str(binding["tenant_id"])
        user_id = str(binding["user_id"])
        history_rows: list[dict[str, Any]] = []
        message = await self._conversations.message(
            message_id, tenant_id=tenant_id, user_id=user_id
        )
        if message is not None:
            failure = DshEventMapper(
                kernel_version=str(binding.get("kernel_version") or "0.1.0-rc.6")
            ).runtime_failure(
                runtime_id=str(binding["runtime_id"]),
                session_id=str(binding["kernel_session_id"]),
                profile_version=str(binding["profile_version"]),
                cursor=9_200_000_000_000_000,
                message="DSH runtime reports no session for the claimed turn",
            )
            await self._events.persist_batch(
                [
                    KernelEventWrite(
                        event=failure,
                        projected=self._events.project(failure, message_id=message_id),
                    )
                ],
                tenant_id=tenant_id,
                user_id=user_id,
                conversation_id=str(binding["conversation_id"]),
                message_id=message_id,
            )
            rows = await self._events.all_for_message(
                message_id, tenant_id=tenant_id, user_id=user_id
            )
            history_rows = self._compact_history_events(rows)
        await self._finalizer.finalize(
            binding=binding,
            message_id=message_id,
            status="failed",
            assistant=TurnAssistantProjection(content="", execution_events=history_rows),
        )
        return True

    async def recover(self, binding: dict[str, Any]) -> dict[str, Any]:
        """Repair a stale lock only when its durable event log proves termination.

        兜底：若无终态事件（turn 中途死亡未写事件），且 active_turn 已运行
        超过阈值（10 分钟），直接置 failed 释放锁。每次请求都会走 recover()，
        无需单独定时任务。
        """

        message_id = str((binding.get("active_turn") or {}).get("message_id") or "")
        if not message_id:
            return binding
        try:
            finalized = await self.finalize_persisted_terminal(binding=binding, message_id=message_id)
            if not finalized:
                try:
                    await self._coordinator.restore(binding)
                except DshSessionMissingError:
                    await self._finalize_orphaned_claim(binding, message_id)
                else:
                    if (binding.get("active_turn") or {}).get("turn_context", {}).get("selected_command_id"):
                        await self.ingest_once(binding=binding, message_id=message_id)
                    else:
                        # 保留 HEAD 兜底：会话仍存活但无终态事件时按运行时长回收陈旧锁。
                        active = dict(binding.get("active_turn") or {})
                        started_at = active.get("started_at")
                        if started_at and isinstance(started_at, datetime):
                            if datetime.now(tz=timezone.utc) - started_at > timedelta(minutes=10):
                                await self._finalizer.finalize(
                                    binding=binding,
                                    message_id=message_id,
                                    status="failed",
                                    clear_conversation=True,
                                )
            current = await self._bindings.current(
                str(binding["conversation_id"]),
                tenant_id=str(binding["tenant_id"]),
                user_id=str(binding["user_id"]),
            )
            return current or binding
        except Exception as exc:
            log_print(f"[dsh_runtime.turn_recovery.recover] suppressed {type(exc).__name__}: {exc}", flush=True)
            return binding

    @staticmethod
    def _assistant_text(rows: list[dict[str, Any]]) -> str:
        value = ""
        for row in rows:
            if row.get("item_kind") != "final_answer":
                continue
            text = str((row.get("payload") or {}).get("text") or "")
            value = text if row.get("type") == "item.completed" else value + text
        return value

    @staticmethod
    def _compact_history_events(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [row for row in rows if row.get("type") != "item.delta"]

    @staticmethod
    def _browser_intervention(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
        for row in reversed(rows):
            candidate = (row.get("payload") or {}).get("browser_intervention")
            if isinstance(candidate, dict) and candidate.get("suspension_id"):
                return dict(candidate)
        return None
