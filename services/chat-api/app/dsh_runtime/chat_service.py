"""Application use case for the formal DSH-backed ASKAI Chat API."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from pymongo.errors import DuplicateKeyError

from app.core.db import get_db
from app.dsh_runtime.bindings import BindingReplacementConflict, KernelBindingRepository
from app.infrastructure.observability.config import log_print
from app.dsh_runtime.contracts import CancelSessionRequest
from app.dsh_runtime.conversation import ConversationRepository
from app.dsh_runtime.conversation.participants_repository import SessionParticipantsRepository
from app.dsh_runtime.events import KernelEventRepository
from app.dsh_runtime.events.live_stream import LiveTurnStream
from app.dsh_runtime.events.projection_writer import ProjectionScope
from app.dsh_runtime.events.turn_channel import TurnEventRegistry
from app.dsh_runtime.gateway import DshAgentKernelGateway
from app.dsh_runtime.locale import resolve_turn_locale
from app.dsh_runtime.profile.selected_plugin_scope import selected_plugin_scope
from app.dsh_runtime.profile.service import RuntimeProfilePublisher
from app.dsh_runtime.profile.synchronizer import ConversationProfileSynchronizer
from app.dsh_runtime.runtime_coordinator import RuntimeCoordinator
from app.dsh_runtime.session_access import (
    AccessLease,
    SessionReadAuthorizer,
    SessionReadDeniedError,
)
from app.dsh_runtime.temporal_context import build_temporal_context
from app.dsh_runtime.turn_cancellation import TurnCancellationCoordinator
from app.dsh_runtime.turn_runner import DshTurnRunner
from app.dsh_runtime.turn_finalization import TurnStateFinalizer
from app.dsh_runtime.turn_recovery import TurnTerminalRecovery
from app.enterprise_capabilities.evidence import ExecutionEvidenceRepository
from app.dsh_runtime.events.authoritative_delivery import DeliveryStore

if TYPE_CHECKING:  # pragma: no cover - 仅类型标注，运行时不导入
    from app.employees.model import EmployeeProfile


@dataclass(frozen=True)
class PreparedTurn:
    conversation_id: str
    message_id: str
    binding_id: str
    user_message_id: str = ""


class ConversationBusyError(RuntimeError):
    pass


# The POST stream's producer wait reauthorizes at least this often even while
# the live queue is idle (one-second monotonic authorization timer, plan L48).
_STREAM_AUTH_RECHECK_SECONDS = 1.0
STREAM_HEARTBEAT_SECONDS = 10.0


def _access_revoked_ndjson_line(session_id: str) -> str:
    """The POST stream's terminal NDJSON line (one line, then EOF).

    The durable soft-removal is identical for leave and removal (a single
    ``update_one`` setting ``removed_at``), so the reason reports the removal
    member exactly like the session SSE endpoint's terminal frame.
    """
    return json.dumps(
        {
            "type": "session.access.revoked",
            "session_id": session_id,
            "reason": "participant_removed",
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ) + "\n"


class DshChatService:
    def __init__(
        self,
        *,
        gateway: DshAgentKernelGateway,
        coordinator: RuntimeCoordinator,
        conversations: ConversationRepository,
        bindings: KernelBindingRepository,
        events: KernelEventRepository,
        profiles: RuntimeProfilePublisher,
        kernel_version: str,
        turn_events: TurnEventRegistry | None = None,
        execution_evidence: ExecutionEvidenceRepository | None = None,
        authoritative_deliveries: DeliveryStore | None = None,
        topic_admission: Any | None = None,
    ) -> None:
        self._gateway = gateway
        self._coordinator = coordinator
        self._conversations = conversations
        self._bindings = bindings
        self._events = events
        self._profiles = profiles
        self._profile_sync = ConversationProfileSynchronizer(profiles, coordinator)
        self._turn_events = turn_events
        # 话题准入闸门（组织级 allowlist / denylist）。必须在模型调用前强制，
        # 且必须是显式注入的：缺省即视为装配错误，绝不静默放行。
        self._topic_admission = topic_admission
        self._turn_runner = DshTurnRunner(
            gateway=gateway,
            conversations=conversations,
            bindings=bindings,
            events=events,
            profiles=profiles,
            kernel_version=kernel_version,
            turn_events=turn_events,
            execution_evidence=execution_evidence,
            authoritative_deliveries=authoritative_deliveries,
        )
        self._tasks: dict[str, asyncio.Task[str]] = {}
        self._turn_outcomes: dict[str, str] = {}
        self._live_streams: dict[str, LiveTurnStream] = {}
        self._finalizer = TurnStateFinalizer(bindings, conversations)
        self._terminal_recovery = TurnTerminalRecovery(
            gateway=gateway,
            conversations=conversations,
            bindings=bindings,
            events=events,
            profiles=profiles,
            authoritative_deliveries=authoritative_deliveries,
        )
        self._cancellation = TurnCancellationCoordinator(
            gateway=gateway,
            runtime_coordinator=coordinator,
            conversations=conversations,
            bindings=bindings,
            recovery=self._terminal_recovery,
            task_for_message=self._tasks.get,
        )

    async def prepare_turn(
        self,
        *,
        tenant_id: str,
        user_id: str,
        conversation_id: str | None,
        text: str,
        model_instance_id: str | None,
        timezone_name: str | None,
        images: list[dict[str, Any]],
        documents: list[dict[str, Any]],
        knowledge_qa_enabled: bool = False,
        knowledge_base_ids: list[str] | None = None,
        knowledge_document_ids: list[str] | None = None,
        trusted_turn_context: dict[str, Any] | None = None,
        language_name: str | None = None,
        selected_writing_skill_id: str | None = None,
        selected_skill_id: str | None = None,
        selected_command_id: str | None = None,
        project_id: str = "default",
        claim_token: str | None = None,
        user_message_id: str | None = None,
        employee_profile: "EmployeeProfile | None" = None,
        approval_ticket_id: str = "",
        turn_selection: "TurnCapabilitySelection | None" = None,
    ) -> PreparedTurn:
        gate = self._topic_admission
        if gate is None:
            # 装配期漏注入时宁可拒绝也不放行：准入是治理承诺，不是可选装饰。
            raise RuntimeError("topic admission is not configured")
        await gate.require(tenant_id=tenant_id, user_id=user_id, text=text)
        temporal_context = build_temporal_context(timezone_name)
        locale = resolve_turn_locale(text, explicit=language_name)
        turn_context = {
            "knowledge_qa_enabled": bool(knowledge_qa_enabled),
            "knowledge_base_ids": list(dict.fromkeys(str(item) for item in list(knowledge_base_ids or []) if str(item))),
            "knowledge_document_ids": list(dict.fromkeys(str(item) for item in list(knowledge_document_ids or []) if str(item))),
            "images": self._safe_attachments(images),
            "documents": self._safe_attachments(documents),
            # Server-only original request used to exclude the active user row
            # when a capability semantically selects prior-turn evidence. The
            # DSH Host allowlist deliberately filters this field.
            "user_request": text,
            # 061 R-6 / A4：审批票据随 turn 一路透传到浏览器执行侧；
            # 无审批/legacy 路径为空串（零行为变化）。
            "approval_ticket_id": str(approval_ticket_id or ""),
        }
        # Trusted selection references. The Host resolves these opaque IDs
        # only against its immutable Runtime Profile; arbitrary instructions
        # and the server-only user_request field never cross that contract.
        if selected_writing_skill_id:
            turn_context["selected_writing_skill_id"] = str(selected_writing_skill_id)
        if selected_skill_id:
            turn_context["selected_skill_id"] = str(selected_skill_id)
        if selected_command_id:
            turn_context["selected_command_id"] = str(selected_command_id)
        # 067 FR-011：本轮能力选择（插件多选 / 本体范围 / 记忆范围）进 turn_context。
        # 空选择不写任何键，未使用选择器时请求与行为逐字段等价（FR-014）。
        if turn_selection is not None:
            turn_context.update(turn_selection.turn_context())
        selection_plugin_ids = list(turn_selection.plugin_ids) if turn_selection is not None else []
        # The initiator is stamped into the durable claimed turn's metadata
        # (claim_turn) for the approval stamp and the initiator-only cancel.
        # Absent means "unknown" and fails closed.
        turn_metadata = {
            "language": "zh" if locale.startswith("zh") else "en",
            "locale": locale,
            "initiator_user_id": user_id,
        }
        turn_context["language"] = turn_metadata["language"]
        # This argument is only supplied by internal authenticated endpoints
        # (for example browser resume). It is never copied from ChatRequest.
        if trusted_turn_context:
            browser_resume = trusted_turn_context.get("browser_resume")
            if isinstance(browser_resume, dict):
                turn_context["browser_resume"] = dict(browser_resume)
        binding: dict[str, Any] | None = None
        binding_is_new = False
        other_member = False
        authorizer: SessionReadAuthorizer | None = None
        if conversation_id:
            # Turn admission (session-sharing plan todos 13/2): the shared
            # owner-or-ACTIVE-participant predicate is the initial access
            # gate -- the session doc's user_id (owner) OR an active
            # session_participants row through is_member()'s removed_at
            # filter. Everyone else is invisible (SessionReadDeniedError is
            # a LookupError -> 404), never 403.
            authorizer = SessionReadAuthorizer(get_db())
            initial_lease = await authorizer.authorize_read(
                conversation_id, tenant_id=tenant_id, user_id=user_id
            )
            is_owner = initial_lease.role == "owner"
            if not is_owner:
                # A participant speaker always has another member: the owner.
                other_member = True
            binding = await self._bindings.current(conversation_id, tenant_id=tenant_id, user_id=user_id)
            if binding is None:
                binding_is_new = True
                # Conversations created before the DSH cut-over (and empty
                # scheduled-task targets) are ASKAI business records without
                # a Kernel Binding. Continue them by creating the first DSH
                # binding; never route them through the legacy Runtime.
                profile = await self._profiles.publish_model_profile(
                    tenant_id=tenant_id,
                    actor_id=user_id,
                    user_id=user_id,
                    model_instance_id=model_instance_id,
                    activate=False,
                    **await selected_plugin_scope(tenant_id, user_id, selected_skill_id, selected_command_id),
                )
                try:
                    binding = await self._coordinator.create_binding(
                        tenant_id=tenant_id,
                        user_id=user_id,
                        conversation_id=conversation_id,
                        profile_version=profile.profile_version,
                        model_instance_id=profile.model_instance_id,
                        # 续用历史会话时以其自身 project_id 为权威（046 FR-004）；
                        # 客户端上报值不可信，不作为绑定归属来源。
                        source_workspace_id=project_id or None,
                    )
                except DuplicateKeyError:
                    # 并发首轮：唯一索引只放行一个创建者，失败方的 Kernel
                    # session 已由 coordinator 内 dispose 并原样抛出。这里重
                    # 解析胜者的 binding 继续本轮，而不是让 DuplicateKeyError
                    # 漏成 500；胜者 binding 取自库，需走下方 restore 注册。
                    binding_is_new = False
                    binding = await self._bindings.current(
                        conversation_id, tenant_id=tenant_id, user_id=user_id
                    )
                    if binding is None:
                        raise ConversationBusyError(
                            "another DSH turn is already running for this Conversation"
                        ) from None
            if str(binding.get("execution_location") or "server") != "server":
                raise ValueError("this Code task must continue on its bound desktop Runtime")
            if is_owner and model_instance_id is None:
                # Q11 [review-3] (session-sharing plan todo 13): the
                # predecessor's-model restriction applies only when the
                # conversation has another active member -- only the
                # no-explicit-model turn consumes it. An admitted participant
                # speaker always has the owner as that other member
                # (other_member is already True above).
                other_member = bool(await SessionParticipantsRepository(get_db()).list(
                    conversation_id, tenant_id=tenant_id,
                ))
            active_status = str((binding.get("active_turn") or {}).get("status") or "")
            if active_status and active_status not in {"completed", "failed", "cancelled"}:
                binding = await self._terminal_recovery.recover(binding)
                active_status = str((binding.get("active_turn") or {}).get("status") or "")
            elif active_status in {"completed", "failed", "cancelled"}:
                terminal_message_id = str((binding.get("active_turn") or {}).get("message_id") or "")
                if terminal_message_id:
                    await self._finalizer.finalize(
                        binding=binding,
                        message_id=terminal_message_id,
                        status=active_status,
                    )
            if active_status and active_status not in {"completed", "failed", "cancelled"}:
                # F2 再准入：同一个 claim token 的重试（客户端超时后重发同一
                # X-User-Message-Id）必须能回到既有那一轮，而不是被当成
                # 「另一轮在跑」直接 409。token 不同则照旧快速 409。
                # （D7 审计修复：a52da72d 引入的 claim token 语义被 7140ef24
                #   合并覆盖丢失，对应的 test_claim_token_readmission.py 长期为红。）
                live_claim_token = str((binding.get("active_turn") or {}).get("claim_token") or "")
                if not (claim_token and live_claim_token and claim_token == live_claim_token):
                    raise ConversationBusyError("another DSH turn is already running for this Conversation")
            sync_model_id = model_instance_id
            if other_member and model_instance_id is None:
                # Q11 [review-3] (session-sharing plan todo 13): with another
                # active member, a no-explicit-model turn resolves to the
                # speaker's own effective default (the tenant catalog default
                # -- no user-level default model exists), never the
                # predecessor's previous_model_id fallback in the synchronizer.
                speaker_default = await self._profiles.compile_model_profile(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    model_instance_id=None,
                )
                sync_model_id = speaker_default.model_instance_id
            try:
                binding = (await self._profile_sync.synchronize(
                    # The successor binding must carry the SPEAKER's identity
                    # (plan todo 13 / R1=A): synchronizer.synchronize takes no
                    # speaker/preset argument, so the speaker is threaded
                    # through the existing call path -- injected here, carried
                    # through restore(), read by rotate_binding. The chat
                    # path's speaker preset is the server default
                    # create_binding resolves.
                    {**binding, "speaker_user_id": user_id, "speaker_preset_id": "askai-enterprise"},
                    tenant_id=tenant_id,
                    user_id=user_id,
                    model_instance_id=sync_model_id,
                    selected_skill_id=selected_skill_id,
                    selected_command_id=selected_command_id,
                    selected_plugin_ids=selection_plugin_ids or None,
                )).binding
            except BindingReplacementConflict as exc:
                raise ConversationBusyError(
                    "another turn refreshed this Conversation; retry on the current binding"
                ) from exc
        else:
            binding_is_new = True
            profile = await self._profiles.publish_model_profile(
                tenant_id=tenant_id,
                actor_id=user_id,
                user_id=user_id,
                model_instance_id=model_instance_id,
                # Conversation profiles include the user's visible Tool set;
                # they are immutable execution snapshots, not tenant defaults.
                activate=False,
                **await selected_plugin_scope(tenant_id, user_id, selected_skill_id, selected_command_id),
            )
            conversation = await self._conversations.create(
                tenant_id=tenant_id,
                user_id=user_id,
                title=text[:120],
                project_id=project_id,
            )
            conversation_id = str(conversation["_id"])
            if employee_profile is not None:
                # 051 FR-003 / D1 修复（2026-11-19）：门户在 output_spec.employee_id
                # 声明的员工在此物化快照（与 POST /sessions 同口径）。失败清理刚建的
                # 空会话后再抛，避免留下孤儿（D2 同类语义）。
                from app.employees.session_binding import bind_employee_to_session

                try:
                    await bind_employee_to_session(
                        session_doc=conversation,
                        user_id=user_id,
                        tenant_id=tenant_id,
                        employee_id=employee_profile.employee_id,
                        profile=employee_profile,
                    )
                except Exception:
                    await self._conversations.delete_if_empty(
                        conversation_id, tenant_id=tenant_id, user_id=user_id
                    )
                    raise
            try:
                binding = await self._coordinator.create_binding(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    conversation_id=conversation_id,
                    profile_version=profile.profile_version,
                    model_instance_id=profile.model_instance_id,
                    # 绑定行自带会话的项目归属：FR-006 的网关反查优先读
                    # source_workspace_id，web 路径此前不写它，用量行的项目
                    # 维度因此塌成 "default"。
                    source_workspace_id=project_id or None,
                )
            except Exception:
                await self._conversations.delete_if_empty(
                    conversation_id, tenant_id=tenant_id, user_id=user_id
                )
                raise

        # After a chat-api restart, gateway._sessions (in-memory) is empty.
        # Reattach an existing binding's session to the gateway so that
        # turn_runner.run() -> gateway.send() finds it instead of raising
        # DshNotFoundError, which turn_runner.py:208 silently suppresses,
        # leaving the turn as a zombie with active_turn=failed.
        # New bindings (create_binding()) already register the session, so
        # restore() is only needed for bindings fetched from the DB.
        if not binding_is_new:
            try:
                binding = await self._coordinator.restore(binding)
            except Exception as exc:
                log_print(
                    f"[dsh_runtime.chat_service] prepare_turn restore failed: {exc}",
                    flush=True,
                )

        message_id = f"msg-{uuid4()}"
        request_id = f"turn-{uuid4()}"
        # 客户端轮次身份（plan todo 4）：端点已在请求边界校验过这个值，因此
        # 存在时按原样落为用户消息 id；否则仍用服务端铸造的 id。助手消息 id
        # 始终由服务端铸造。
        server_user_message_id = f"user-{request_id}"
        effective_user_message_id = user_message_id or server_user_message_id
        stable_claim_token = claim_token or f"claim-{uuid4()}"
        claimed = await self._bindings.claim_turn_authorized(
            str(binding["binding_id"]), message_id=message_id, request_id=request_id,
            claim_token=stable_claim_token,
            turn_context=turn_context,
            turn_metadata=turn_metadata,
        )
        if claimed is None:
            raise ConversationBusyError("another DSH turn is already running for this Conversation")
        if authorizer is not None and conversation_id is not None:
            try:
                # Rechecked immediately after the admission: a removal
                # committed before this read rolls the freshly taken claim
                # back and denies (404), while a removal committing afterwards
                # leaves the claim to the post-claim stream timer.
                await authorizer.authorize_read(
                    conversation_id, tenant_id=tenant_id, user_id=user_id
                )
            except SessionReadDeniedError:
                await self._bindings.finish_turn(
                    str(binding["binding_id"]), message_id=message_id, status="failed"
                )
                raise
        existing_message_id = str((claimed.get("active_turn") or {}).get("message_id") or "")
        if existing_message_id and existing_message_id != message_id:
            # 同 token 再准入（客户端超时后重试）：持久化的 claim 与消息行
            # 已经存在，直接原样返回，不再追加重复的用户消息 / 占位消息 /
            # active_run。回报既有那一轮的持久化用户 id。
            claimed_request_id = str((claimed.get("active_turn") or {}).get("request_id") or "")
            recovered_user_message_id = (
                f"user-{claimed_request_id}" if claimed_request_id else server_user_message_id
            )
            return PreparedTurn(
                conversation_id=str(claimed.get("conversation_id") or conversation_id or ""),
                message_id=existing_message_id,
                binding_id=str(binding["binding_id"]),
                user_message_id=user_message_id or recovered_user_message_id,
            )
        try:
            await self._conversations.append_message(
                conversation_id=conversation_id,
                tenant_id=tenant_id,
                user_id=user_id,
                role="user",
                content=text,
                message_id=effective_user_message_id,
                images=images,
                documents=documents,
                client_supplied_id=user_message_id is not None,
            )
            await self._conversations.append_message(
                conversation_id=conversation_id,
                tenant_id=tenant_id,
                user_id=user_id,
                role="assistant",
                content="",
                message_id=message_id,
            )
            await self._conversations.mark_active_run(
                conversation_id=conversation_id,
                tenant_id=tenant_id,
                user_id=user_id,
                message_id=message_id,
                run_id=request_id,
            )
        except Exception:
            await self._bindings.finish_turn(
                str(binding["binding_id"]), message_id=message_id, status="failed"
            )
            raise
        live_stream = LiveTurnStream()
        self._live_streams[message_id] = live_stream
        if self._turn_events is not None:
            self._turn_events.register(
                ProjectionScope(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    conversation_id=conversation_id,
                    message_id=message_id,
                    kernel_session_id=str(binding["kernel_session_id"]),
                ),
                live_stream,
            )
        task = asyncio.create_task(
            self._turn_runner.run(
                binding=claimed,
                message_id=message_id,
                request_id=request_id,
                text=text,
                temporal_context=temporal_context,
                turn_context=turn_context,
                image_owner_user_id=user_id,
                live_stream=live_stream,
            ),
            name=f"dsh-turn:{message_id}",
        )
        self._tasks[message_id] = task
        task.add_done_callback(lambda finished: self._turn_finished(message_id, finished))
        return PreparedTurn(
            conversation_id=conversation_id,
            message_id=message_id,
            binding_id=str(binding["binding_id"]),
            user_message_id=effective_user_message_id,
        )

    async def wait_turn(self, message_id: str) -> str:
        """Wait for the owned DSH runner, independent of an SSE subscriber."""
        task = self._tasks.get(message_id)
        if task is None:
            return self._turn_outcomes.pop(message_id, "unknown")
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log_print(f"[dsh_runtime.chat_service.wait_turn] suppressed {type(exc).__name__}: {exc}", flush=True)
            return "failed"
        return self._turn_outcomes.pop(message_id, str(task.result() or "unknown"))

    @staticmethod
    def _safe_attachments(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        allowed = {"object_path", "filename", "content_type", "size", "relative_path"}
        return [
            {key: value for key, value in dict(item).items() if key in allowed and value not in (None, "")}
            for item in items[:20]
            if isinstance(item, dict) and str(item.get("object_path") or "").strip()
        ]

    @staticmethod
    async def _stream_lease(
        authorizer: SessionReadAuthorizer,
        conversation_id: str,
        *,
        tenant_id: str,
        user_id: str,
    ) -> AccessLease | None:
        """The stream's lease check; None means authorization was lost."""
        try:
            return await authorizer.authorize_read(
                conversation_id, tenant_id=tenant_id, user_id=user_id
            )
        except SessionReadDeniedError:  # fail-open-exempt: None 表示授权已失效，调用方据此终止流（fail-closed）(061 A6)
            return None

    async def stream(self, turn: PreparedTurn, *, tenant_id: str, user_id: str) -> AsyncIterator[str]:
        live_stream = self._live_streams.get(turn.message_id)
        if live_stream is None:
            raise LookupError("live_turn_stream_not_found")
        # Per-request lock: every lease check is serialized with the response
        # write it guards, so a removal committed before the locked check
        # suppresses the frame, while a write already begun is the single
        # defined in-flight frame followed by terminal revocation.
        authorizer = SessionReadAuthorizer(get_db())
        send_lock = asyncio.Lock()
        pending_event: asyncio.Task[dict[str, Any]] | None = None
        last_write = asyncio.get_running_loop().time()
        try:
            events = live_stream.events().__aiter__()
            while True:
                if pending_event is None:
                    pending_event = asyncio.ensure_future(events.__anext__())
                # Producer wait: the next queued event races a one-second
                # monotonic authorization timer; either wake reauthorizes.
                timer = asyncio.ensure_future(asyncio.sleep(_STREAM_AUTH_RECHECK_SECONDS))
                try:
                    done, _ = await asyncio.wait(
                        {pending_event, timer}, return_when=asyncio.FIRST_COMPLETED
                    )
                finally:
                    timer.cancel()
                async with send_lock:
                    lease = await self._stream_lease(
                        authorizer, turn.conversation_id, tenant_id=tenant_id, user_id=user_id
                    )
                    if lease is None:
                        # On loss: exactly one typed terminal NDJSON line and
                        # EOF, never cancel, and the server run's terminal
                        # outcome is untouched.
                        yield _access_revoked_ndjson_line(turn.conversation_id)
                        return
                    if pending_event in done:
                        try:
                            projected = pending_event.result()
                        except StopAsyncIteration:
                            pending_event = None
                            break
                        pending_event = None
                        row = dict(projected)
                        row.setdefault("session_id", turn.conversation_id)
                        row.setdefault("task_id", turn.conversation_id)
                        yield json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
                        last_write = asyncio.get_running_loop().time()
                    elif asyncio.get_running_loop().time() - last_write >= STREAM_HEARTBEAT_SECONDS:
                        yield "\n"
                        last_write = asyncio.get_running_loop().time()
        finally:
            if pending_event is not None:
                pending_event.cancel()
            live_stream.detach()
            if self._live_streams.get(turn.message_id) is live_stream:
                self._live_streams.pop(turn.message_id, None)

    async def snapshot(
        self,
        message_id: str,
        *,
        tenant_id: str,
        user_id: str,
        after_cursor: int,
    ) -> dict[str, Any]:
        message = await self._conversations.message(
            message_id, tenant_id=tenant_id, user_id=user_id
        )
        if message is None:
            raise LookupError("message_not_found")
        binding = await self._bindings.by_message(message_id, tenant_id=tenant_id, user_id=user_id)
        if (message.get("execution_location") == "desktop" or message_id.startswith("desktop-msg-")
                or (binding or {}).get("execution_location") == "desktop"):
            from .desktop_terminal import desktop_snapshot
            return await desktop_snapshot(self._conversations, self._bindings, binding, message, message_id,
                                          tenant_id, user_id, after_cursor)
        if (binding and str((binding.get("active_turn") or {}).get("status")) == "running"
                and self._gateway.is_attached(str(binding["kernel_session_id"]))):
            try:
                binding = await self._coordinator.restore(binding)
                await self._terminal_recovery.ingest_once(
                    binding=binding, message_id=message_id
                )
            except Exception as exc:
                log_print(
                    f"[dsh_runtime.chat_service] restore/ingest_once for "
                    f"message {message_id} failed, proceeding with stale binding: {exc}",
                    flush=True,
                )
        from .steering.projection import initiator
        from .events.repository import KernelEventRepository
        private = isinstance(self._events, KernelEventRepository) and initiator(message, user_id, binding)
        # 前端按 next_cursor 逐页拉取，单次快照只返回有界增量，
        # 避免长会话一次性把全部事件读入内存。
        rows = await self._events.list_for_message(
            message_id,
            tenant_id=tenant_id,
            user_id=user_id,
            after_cursor=after_cursor,
            limit=1000,
            **({"initiator": True} if private else {}),
        )
        all_rows = await self._events.all_for_message(message_id, tenant_id=tenant_id, user_id=user_id)
        terminal = next(
            (row for row in reversed(all_rows) if row.get("type") in {"run.completed", "run.failed", "run.cancelled"}),
            None,
        )
        next_cursor = max(
            [after_cursor, *[int(row.get("stream_seq_end") or row.get("stream_seq") or 0) for row in rows]]
        )
        status = "live" if terminal is None else str(terminal["type"]).removeprefix("run.")
        return {
            "message_id": message_id,
            "session_id": str(message.get("session_id") or ""),
            "status": status,
            "exit_reason": status,
            "events": rows,
            "next_cursor": next_cursor,
            "next_index": next_cursor,
            "live": terminal is None,
        }

    async def cancel(self, conversation_id: str, *, tenant_id: str, user_id: str,
                     expected_message_id: str | None = None) -> bool:
        return await self._cancellation.cancel(
            conversation_id, tenant_id=tenant_id, user_id=user_id, expected_message_id=expected_message_id
        )

    async def dispose_conversation(self, conversation_id: str, *, tenant_id: str, user_id: str) -> None:
        await self._conversations.owned(conversation_id, tenant_id=tenant_id, user_id=user_id)
        # Conversation-scoped dispose (session-sharing plan todo 12): every
        # binding row for the conversation is disposed, not just the
        # owner-scoped current() one -- belt-and-suspenders, since rotation
        # predecessors are already disposed by profile/synchronizer.py.
        bindings = await self._bindings.list_for_conversation(conversation_id, tenant_id=tenant_id)
        for binding in bindings:
            try:
                binding = await self._coordinator.restore(binding)
                if str((binding.get("active_turn") or {}).get("status")) == "running":
                    await self._gateway.cancel(
                        CancelSessionRequest(
                            session_id=str(binding["kernel_session_id"]), cause="conversation_deleted"
                        )
                    )
                await self._gateway.dispose_session(str(binding["kernel_session_id"]))
            except Exception as exc:  # fail-open-exempt: dispose 逐 binding 容错，标记 pending 后继续，不参与门禁判定 (061 A6)
                log_print(f"[dsh_runtime.chat_service.dispose_conversation] suppressed {type(exc).__name__}: {exc}", flush=True)
                await self._bindings.mark_disposed(str(binding["binding_id"]), pending=True)
                continue
            await self._bindings.mark_disposed(str(binding["binding_id"]))

    async def shutdown(self) -> None:
        tasks = list(self._tasks.values())
        if tasks:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    def _turn_finished(self, message_id: str, task: asyncio.Task[str]) -> None:
        self._tasks.pop(message_id, None)
        self._turn_outcomes[message_id] = (
            "cancelled" if task.cancelled()
            else ("failed" if task.exception() else str(task.result() or "unknown"))
        )
        if len(self._turn_outcomes) > 1000:
            self._turn_outcomes.pop(next(iter(self._turn_outcomes)))
        live_stream = self._live_streams.get(message_id)
        if live_stream is not None:
            live_stream.finish()
