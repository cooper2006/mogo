"""Formal Chat API backed exclusively by the DSH runtime application."""

from __future__ import annotations

from app.dsh_runtime.profile.skills.selection import SelectedSkillError
from app.dsh_runtime.desktop_rotation import DesktopSuccessor, rotate_desktop
import os
from typing import Any, Literal

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from app.capability_preferences.effective import knowledge_defaults
from app.capability_preferences.turn_selection import normalize_selection
from app.capability_preferences.turn_defaults import (
    resolve_default_employee,
    resolve_default_model,
    turn_capability_document,
)
from app.api.chat_attachments import LocalFile
from app.api.dsh_access_messages import (
    code_capability_denied,
    desktop_automation_capability_denied,
)
from app.enterprise_capabilities.availability.errors import ProfileDependencyUnavailable
from app.api.endpoints.auth import _resolve_session_user
from app.core.config import get_settings
from app.core.db import get_db
from app.core.ids import is_valid_backend_id
from app.core.quota_policy import QuotaExceededError, assert_quota_available
from app.core.tenant import add_tenant_scope, resolve_tenant_id
from app.dsh_runtime.application import dsh_runtime_application
from app.dsh_runtime.chat_service import ConversationBusyError, STREAM_HEARTBEAT_SECONDS
from app.dsh_runtime.conversation import ConversationRepository
from app.dsh_runtime.conversation.repository import (
    MessageSequenceConflict,
    UserMessageIdConflict,
)
from app.dsh_runtime.conversation.participants_repository import SessionParticipantsRepository
from app.dsh_runtime.errors import DshRuntimeError
from app.dsh_runtime.session_live import MESSAGE_ID_RE
from app.dsh_runtime.desktop_terminal import CancelConflict
from app.dsh_runtime.turn_cancellation import (
    CancelNotAllowedError,
    assert_run_initiator,
    member_conversation,
)
from app.utils.oss_uploader import AliyunOSSUploader
from app.utils.uploads import read_upload_with_limit
from app.dsh_runtime.desktop_binding import DesktopSessionIdentity
from app.dsh_runtime.turn_admission import PLUGIN_COMMAND_PREFIX, PLUGIN_SKILL_PREFIX, admit_skill_selection
from app.governance.position_policy import MongoEmployeePolicyResolver
from app.governance.audit import record_position_policy_event
from app.governance.topic_admission import TopicAdmissionDenied
from app.api.principal import _identity_tenant
from app.employees.session_binding import (
    EmployeeBindError,
    employee_turn_overrides,
    resolve_bindable_employee,
)


router = APIRouter(tags=["dsh-chat"])


async def _require_code_capability(
    tenant_id: str, user_id: str, accept_language: str | None = None,
) -> None:
    if not isinstance(accept_language, str):
        accept_language = None
    policy = await MongoEmployeePolicyResolver().resolve(tenant_id, user_id)
    if not policy.allows_capability("code_generation"):
        await record_position_policy_event(
            tenant_id=tenant_id, user_id=user_id, action="capability.denied", target="code_generation",
        )
        raise HTTPException(
            status_code=403,
            detail={"code": "position_role_denied", "message": code_capability_denied(accept_language)},
        )

async def _require_desktop_preset_capability(
    tenant_id: str, user_id: str, preset_id: str = "code", accept_language: str | None = None,
) -> None:
    """桌面预设权限：``code`` 预设要求代码生成能力，原生桌面预设接受浏览器自动化或代码生成。"""
    if not isinstance(accept_language, str):
        accept_language = None
    if str(preset_id or "code") != "askai-desktop-native":
        await _require_code_capability(tenant_id, user_id, accept_language)
        return
    policy = await MongoEmployeePolicyResolver().resolve(tenant_id, user_id)
    if policy.allows_capability("browser_automation") or policy.allows_capability("code_generation"):
        return
    await record_position_policy_event(
        tenant_id=tenant_id, user_id=user_id, action="capability.denied", target="browser_automation",
    )
    raise HTTPException(
        status_code=403,
        detail={"code": "position_role_denied", "message": desktop_automation_capability_denied(accept_language)},
    )


async def _require_topic_admission(*, tenant_id: str, user_id: str, text: str) -> None:
    """Enforce the organization's topic policy before any turn is claimed.

    桌面端与实时语音等旁路入口必须和服务端回合共用同一道闸门，否则组织
    在管理端配置的 allowlist/denylist 只在一条路径上生效。
    """
    gate = dsh_runtime_application.topic_admission
    if gate is None:
        raise HTTPException(
            status_code=503,
            detail={"code": "topic_admission_not_configured", "message": "话题准入未装配，本次任务未执行"},
        )
    try:
        await gate.require(tenant_id=tenant_id, user_id=user_id, text=text)
    except TopicAdmissionDenied as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": "topic_admission_denied", "message": str(exc)},
        ) from exc


class Attachment(BaseModel):
    object_path: str | None = None
    relative_path: str | None = Field(default=None, max_length=1024)
    url: str | None = None
    signed_url: str | None = None
    filename: str | None = None
    content_type: str | None = None
    size: int | None = None


class Message(BaseModel):
    role: str
    content: str
    images: list[Attachment] | None = None
    documents: list[Attachment] | None = None


class OntologySelection(BaseModel):
    """067 本轮本体范围：``all`` 不携带过滤（等价现状），``selected`` 才带 ids。"""

    scope: Literal["all", "selected"] = "all"
    ids: list[str] | None = None


class ChatRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    messages: list[Message]
    model: str | None = None
    model_id: str | None = Field(default=None, alias="modelId")
    output_spec: dict[str, Any] | None = None
    upstream_context: dict[str, Any] | None = None
    knowledge_qa_enabled: bool = Field(
        default=False,
        alias="knowledgeQaEnabled",
        description="Strict internal-knowledge-only mode. False keeps DSH automatic retrieval enabled.",
    )
    knowledge_base_ids: list[str] | None = Field(default=None, alias="knowledgeBaseIds")
    knowledge_document_ids: list[str] | None = Field(default=None, alias="knowledgeDocumentIds")
    selected_plugin_ids: list[str] | None = Field(default=None, alias="selectedPluginIds")
    ontology: OntologySelection | None = None
    memory_scope: str | None = Field(default=None, alias="memoryScope")
    timezone: str | None = Field(default=None, min_length=1, max_length=100)


class CancelRequest(BaseModel):
    expected_message_id: str | None = Field(default=None, min_length=1, max_length=256)
    session_id: str


class DesktopRuntimeProfileRequest(BaseModel):
    local_workspace: bool = Field(default=False, alias="localWorkspace")
    model_id: str | None = Field(default=None, alias="modelId")
    profile_version: str | None = Field(default=None, alias="profileVersion", max_length=128)


class DesktopSessionCommitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    runtime_id: str = Field(min_length=1, max_length=256)
    kernel_session_id: str = Field(min_length=1, max_length=256)
    dsh_workspace_id: str = Field(min_length=1, max_length=256)
    profile_version: str = Field(min_length=1, max_length=256)
    model_instance_id: str = Field(min_length=1, max_length=256)
    device_id: str = Field(min_length=1, max_length=256)
    source_workspace_id: str = Field(min_length=1, max_length=256)
    git_branch: str | None = Field(default=None, max_length=256)
    source_ref: str | None = Field(default=None, max_length=512)
    base_commit: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{40,64}$")
    detached_head: bool = False
    execution_mode: Literal["local", "worktree"] = "local"
    worktree: bool = False
    title: str = Field(default="Code task", max_length=500)


class DesktopNativeSessionCommitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    runtime_id: str = Field(min_length=1, max_length=256)
    kernel_session_id: str = Field(min_length=1, max_length=256)
    profile_version: str = Field(min_length=1, max_length=256)
    model_instance_id: str = Field(min_length=1, max_length=256)
    device_id: str = Field(min_length=1, max_length=256)
    title: str = Field(default="Desktop task", max_length=500)


class DesktopTurnStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(min_length=1, max_length=256)
    message_id: str = Field(min_length=1, max_length=256)
    text: str = Field(max_length=2_000_000)
    local_files: list[LocalFile] = Field(default_factory=list, max_length=20)
    reasoning_level: str | None = Field(default=None, alias="reasoningLevel", pattern=r"^[a-z]{1,16}$")

class DesktopGitStateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(min_length=1, max_length=256)
    git_branch: str = Field(min_length=1, max_length=256)
    head_commit: str = Field(pattern=r"^[0-9a-fA-F]{40,64}$")


class DesktopTurnEventsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(min_length=1, max_length=256)
    message_id: str = Field(min_length=1, max_length=256)
    events: list[dict[str, Any]] = Field(max_length=500)


class DesktopTurnCancelRequest(BaseModel):
    expected_message_id: str | None = Field(default=None, min_length=1, max_length=256)
    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(min_length=1, max_length=256)
    reason: str = Field(default="user_cancelled", min_length=1, max_length=200)


class DesktopRuntimeRebindRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(min_length=1, max_length=256)
    runtime_id: str = Field(min_length=1, max_length=256)
    profile_version: str = Field(min_length=1, max_length=256)


class ApiResponse(BaseModel):
    code: int = 0
    message: str | None = None
    data: object | None = None


def _latest_user(request: ChatRequest) -> Message:
    for message in reversed(request.messages):
        if message.role.strip().lower() == "user":
            return message
    raise HTTPException(status_code=400, detail="A user message is required")


async def _identity(authorization: str | None) -> tuple[str, str, dict[str, Any]]:
    resolved = await _resolve_session_user(authorization if isinstance(authorization, str) else None)
    user = resolved["user"]
    return _identity_tenant(resolved), str(user.get("_id") or ""), user


def _accepted_user_message_id(candidate: str | None) -> str | None:
    """Parse the optional client turn identity at the request boundary.

    Session-sharing realtime plan todo 4: a missing, overlong, or unsafe
    ``X-User-Message-Id`` is ignored - never a 4xx by itself - so the turn
    falls back to the server-minted id and authoritative reconciliation.
    """
    if not isinstance(candidate, str) or not MESSAGE_ID_RE.fullmatch(candidate):
        return None
    return candidate


def _estimated_quota_tokens(request: ChatRequest) -> int:
    """请求前预扣估算：输入字符数粗估 + 回复预留。

    仅用于原子预扣；响应后由用量记录按实际 total_tokens 差额修正。
    """
    chars = sum(len(str(getattr(m, "content", "") or "")) for m in request.messages)
    return max(1, chars // 4 + 128)


@router.post("/chat/completions")
async def chat_completions(
    request: ChatRequest,
    authorization: str | None = Header(default=None),
    x_user_message_id: str | None = Header(default=None),
):
    return await _start_chat_completions(
        request,
        authorization,
        user_message_id=_accepted_user_message_id(x_user_message_id),
    )


async def _start_chat_completions(
    request: ChatRequest,
    authorization: str | None,
    *,
    trusted_turn_context: dict[str, Any] | None = None,
    user_message_id: str | None = None,
):
    """Internal start helper; trusted context is never part of ChatRequest."""
    tenant_id, user_id, user = await _identity(authorization)
    latest = _latest_user(request)
    if len(latest.images or []) + len(latest.documents or []) > 20:
        raise HTTPException(status_code=400, detail="Too many attachments for one turn")
    text = latest.content.strip()
    if not text:
        raise HTTPException(status_code=400, detail="A non-empty text message is required")
    try:
        quota_summary = await assert_quota_available(
            tenant_id, user, _estimated_quota_tokens(request)
        )
    except QuotaExceededError as exc:
        raise HTTPException(status_code=402, detail=str(exc)) from exc
    output_spec = dict(request.output_spec or {})
    selected_skill_id = str(output_spec.get("selected_skill_id") or output_spec.get("selectedSkillId") or "").strip()
    # 009 T009：把该轮的请求上下文交给 PreToolUse 钩子。`request` 必须传真实数据，
    # 否则 require_field 规则对空 payload 恒判"缺字段"→ 配了该规则就全量封锁
    # （001 审计发现并修掉，2026-10-03）。
    # 注意：这里是 **turn 级** 钩子——本轮尚未选定工具，`tool` 为轮次动作 dsh_turn。
    # **工具级**拦截在真实工具调用点执行：`EnterpriseToolService._authorize` 经
    # `run_pre_tool_use` 用真实 toolName/arguments 求值同一套规则（按工具名配置的
    # deny_tool/require_field 在那里才真正命中，2026-10-03 009 修复）。
    # A3：审批 token 只接受内部可信 turn context（例如浏览器 resume 端点注入），
    # 客户端可控的 ChatRequest.output_spec 绝不能进入这里。目前 chat 侧没有可信
    # token 来源，因此为空串——门禁链路打通但语义与现状完全一致（fail-closed 不变）。
    trusted_selection_context = dict(trusted_turn_context or {})
    # 067 FR-011：本轮能力选择（插件多选 / 本体范围 / 记忆范围）只用于本轮，
    # 不写回偏好与会话基线；未声明时为空选择，行为与现状逐字段一致（FR-014）。
    turn_selection = normalize_selection(
        plugin_ids=request.selected_plugin_ids,
        ontology_scope=getattr(request.ontology, "scope", None),
        ontology_ids=getattr(request.ontology, "ids", None),
        memory_scope=request.memory_scope,
    )
    try:
        skill_selection = await admit_skill_selection(
            tenant_id=tenant_id,
            user_id=user_id,
            selected_skill_id=selected_skill_id,
            tool="dsh_turn",
            approval_token=str(trusted_selection_context.get("approval_token") or ""),
            approval_action_id=str(trusted_selection_context.get("approval_action_id") or ""),
            request={
                "text": text,
                "selected_skill_id": selected_skill_id,
                "output_spec": output_spec,
                "conversation_id": str(output_spec.get("task_id") or output_spec.get("session_id") or ""),
                # 019: per-request harness mode (thick/thin). Falls back to the
                # HARNESS_MODE setting when the caller does not specify one.
                "harness_mode": str(output_spec.get("harness_mode") or get_settings().HARNESS_MODE or "thick"),
            },
            session_id=str(output_spec.get("task_id") or output_spec.get("session_id") or ""),
        )
    except PermissionError as exc:
        if selected_skill_id and not selected_skill_id.startswith((PLUGIN_SKILL_PREFIX, PLUGIN_COMMAND_PREFIX)):
            raise HTTPException(status_code=403, detail=SelectedSkillError().detail()) from exc
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (LookupError, ValueError) as exc:
        if selected_skill_id and not selected_skill_id.startswith((PLUGIN_SKILL_PREFIX, PLUGIN_COMMAND_PREFIX)):
            raise HTTPException(status_code=400, detail=SelectedSkillError().detail()) from exc
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if skill_selection.selected_command_id and (
        latest.images or latest.documents or getattr(latest, "knowledge_references", None)
    ):
        raise HTTPException(status_code=400, detail="plugin_command_attachments_not_supported")
    conversation_id = str(output_spec.get("task_id") or output_spec.get("session_id") or "").strip() or None
    from app.product.operations import govern_chat_selection
    await govern_chat_selection(request, main_id=tenant_id, user_id=user_id,
                               selection=skill_selection, user_message_id=user_message_id)
    # 051 FR-003：员工档案注入（知识库挂载 / 模型配置）在会话级生效——从会话快照读取，
    # 与调用方显式参数取并集（知识库）或优先员工模型配置（模型）。未声明员工路径不变。
    employee_kb_ids: list[str] = []
    employee_model_id: str | None = None
    # 会话权威项目归属（046 FR-004）：已有会话以其 chat_sessions.project_id
    # 为准。客户端上报的 output_spec.project_id 只是提示，不得覆盖服务端事实。
    session_row: dict[str, Any] | None = None
    session_project_id = ""
    if conversation_id:
        try:
            from app.employees.injection import employee_profile_from_session
            from app.core.ids import to_backend_id

            session_row = await get_db().chat_sessions.find_one(
                add_tenant_scope({"_id": to_backend_id(conversation_id), "user_id": str(user_id)}, tenant_id),
                {"employee_profile": 1, "project_id": 1, "capability_baseline": 1},
            )
            session_project_id = str((session_row or {}).get("project_id") or "").strip()
            emp_profile = employee_profile_from_session(session_row or {})
            if emp_profile is not None:
                employee_kb_ids = list(dict.fromkeys(str(x) for x in (emp_profile.knowledge_base_ids or []) if str(x)))
                model_cfg = dict(emp_profile.model_config or {})
                if str(model_cfg.get("model_instance_id") or ""):
                    employee_model_id = str(model_cfg["model_instance_id"])
                # 051 FR-006 / T017：员工维度成本经 035 agent_id 链路承接。
                # employee_id 作为 agent 归属链路，仅在无显式 agent_id（能力级
                # 归因优先）时注入，不新建计量体系。
                output_spec.setdefault("agent_id", emp_profile.employee_id or "")
        except Exception:
            employee_kb_ids = []
            employee_model_id = None

    # 066 FR-004 / FR-009 / FR-012 ~ FR-016：未显式指定的能力回落"本会话基线"（已有
    # 会话）或"我的默认"（新建会话，FR-005 语义）。读取失败 → 空文档 → 全部走既有路径。
    capability_defaults = await turn_capability_document(
        tenant_id=tenant_id, user_id=user_id, session_row=session_row,
    )
    # 051 FR-003 / D1 修复（2026-11-19）：客户端在 ``output_spec.employee_id`` 声明的
    # 员工只在**新建会话**时生效（已存在会话不可重绑，沿用会话快照）。校验失败即
    # 4xx 返回、不创建会话；通过后把档案交给 ``prepare_turn`` 在会话创建后物化。
    declared_employee_id = str(output_spec.get("employee_id") or "").strip()
    new_employee_profile = None
    if declared_employee_id and not conversation_id:
        try:
            new_employee_profile = await resolve_bindable_employee(
                tenant_id=tenant_id,
                user_id=user_id,
                employee_id=declared_employee_id,
            )
        except EmployeeBindError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        overrides = employee_turn_overrides(new_employee_profile)
        employee_kb_ids = list(dict.fromkeys(employee_kb_ids + overrides["knowledge_base_ids"]))
        if overrides["model_instance_id"]:
            employee_model_id = str(overrides["model_instance_id"])
        if overrides["agent_id"]:
            output_spec.setdefault("agent_id", str(overrides["agent_id"]))
    elif not conversation_id:
        # 066 FR-014 / FR-015：未声明员工的新会话用"我的默认员工"；失效则静默跳过。
        default_profile = await resolve_default_employee(tenant_id, user_id, capability_defaults)
        if default_profile is not None:
            new_employee_profile = default_profile
            overrides = employee_turn_overrides(default_profile)
            employee_kb_ids = list(dict.fromkeys(employee_kb_ids + overrides["knowledge_base_ids"]))
            if overrides["model_instance_id"]:
                employee_model_id = str(overrides["model_instance_id"])
            if overrides["agent_id"]:
                output_spec.setdefault("agent_id", str(overrides["agent_id"]))
    baseline_knowledge = knowledge_defaults(capability_defaults)
    if not employee_kb_ids and request.knowledge_base_ids is None and baseline_knowledge["base_ids"]:
        # 066 FR-012：本轮与员工都没指定知识库时，用"我的默认知识库范围"。
        employee_kb_ids = [str(x) for x in baseline_knowledge["base_ids"] if str(x)]
    effective_kb_ids = list(dict.fromkeys(
        [str(x) for x in (request.knowledge_base_ids or []) if str(x)] + employee_kb_ids
    ))
    knowledge_document_ids = list(dict.fromkeys(
        [str(x) for x in (request.knowledge_document_ids or []) if str(x)]
    ))
    effective_model_id = employee_model_id or str(request.model_id or output_spec.get("model_id") or "").strip() or None
    if effective_model_id is None:
        # 066 FR-016：未指定模型 → 偏好默认模型；不可用则回落租户默认（保持 None）。
        effective_model_id = await resolve_default_model(tenant_id, capability_defaults)
    knowledge_qa_enabled = request.knowledge_qa_enabled
    if "knowledge_qa_enabled" not in getattr(request, "model_fields_set", set()):
        if baseline_knowledge["qa_enabled"] is not None:
            knowledge_qa_enabled = bool(baseline_knowledge["qa_enabled"])
    # 会话归属项目（工作区）：已有会话以服务端 chat_sessions.project_id 为权威；
    # 新建会话时按客户端声明写入（repository.create 默认值为 'default'）。
    # 桌面端 Code 会话不走此字段。
    project_id = (
        session_project_id
        or str(output_spec.get("project_id") or "").strip()
        or "default"
    )
    # 001 FR-7：001 脱敏层已对 turn 级请求做 PII 脱敏，必须用脱敏后的原文替换明文，
    # 否则脱敏产物无消费方、明文 PII 进入对话后端（2026-10-03 修复）。
    redacted_request = getattr(skill_selection, "redacted_request", None)
    safe_text = text
    if isinstance(redacted_request, dict) and isinstance(redacted_request.get("text"), str):
        safe_text = redacted_request["text"]
    # F2 再准入（不新增客户端契约）：稳定的 claim token 由「已校验、已回显」的
    # X-User-Message-Id 派生 —— 同一条客户端消息重试会再准入同一轮
    # （claim_turn_authorized 的同 token 回退），换一条消息则铸造新 token 并
    # 照旧快速 409。claim: 前缀把 token 与裸 id 分域。没有 id 则为 None
    # （照旧现场铸造）。
    claim_token = f"claim:{user_message_id}" if user_message_id else None
    try:
        turn = await dsh_runtime_application.require_chat().prepare_turn(
            tenant_id=tenant_id,
            user_id=user_id,
            conversation_id=conversation_id,
            text=safe_text,
            model_instance_id=effective_model_id,
            timezone_name=request.timezone,
            images=[item.model_dump(mode="json") for item in list(latest.images or [])],
            documents=[item.model_dump(mode="json") for item in list(latest.documents or [])],
            knowledge_qa_enabled=knowledge_qa_enabled,
            knowledge_base_ids=effective_kb_ids,
            knowledge_document_ids=knowledge_document_ids,
            trusted_turn_context=trusted_turn_context,
            claim_token=claim_token,
            user_message_id=user_message_id,
            language_name=str(output_spec.get("language") or output_spec.get("locale") or "") or None,
            selected_writing_skill_id=skill_selection.selected_writing_skill_id,
            selected_skill_id=skill_selection.selected_skill_id,
            selected_command_id=skill_selection.selected_command_id,
            project_id=project_id,
            # 061 R-6 / A4：gate 消费放行的票据号透传到 turn_context，
            # 最终写入浏览器动作回执 ActionReceipt.ticket_id。
            approval_ticket_id=getattr(skill_selection, "approval_ticket_id", ""),
            # 051 FR-003 / D1：新建会话声明的员工档案（None = 未声明/已存在会话）。
            employee_profile=new_employee_profile,
            turn_selection=turn_selection,
        )
    except TopicAdmissionDenied as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": "topic_admission_denied", "message": str(exc)},
        ) from exc
    except ConversationBusyError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "session_already_running", "message": str(exc), "session_id": conversation_id},
        ) from exc
    except SelectedSkillError as exc:
        raise HTTPException(status_code=400, detail=exc.detail()) from exc
    except MessageSequenceConflict as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": exc.code, "message": str(exc), "session_id": exc.conversation_id},
        ) from exc
    except UserMessageIdConflict as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": exc.code, "message": str(exc), "session_id": exc.conversation_id},
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": "model_access_denied", "message": str(exc)},
        ) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DshRuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "dsh_runtime_unavailable", "message": str(exc), "retryable": True},
        ) from exc
    return StreamingResponse(
        dsh_runtime_application.require_chat().stream(turn, tenant_id=tenant_id, user_id=user_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "X-Session-Id": turn.conversation_id,
            "X-Message-Id": turn.message_id,
            "X-User-Message-Id": turn.user_message_id,
            "X-Execution-Protocol": "3",
            "X-Agent-Kernel": "dsh",
            # 客户端据此设置读取截止时间：服务端至少每隔这么长时间发一行注释，
            # 超过即说明连接被中间代理切断，而不是任务本身运行缓慢。
            "X-Chat-Heartbeat-Seconds": str(STREAM_HEARTBEAT_SECONDS),
        },
    )


@router.post("/chat")
async def chat_entry(
    request: ChatRequest,
    authorization: str | None = Header(default=None),
):
    return await chat_completions(request, authorization)


@router.post("/desktop/dsh/runtime-profile", response_model=ApiResponse)
async def desktop_runtime_profile(
    payload: DesktopRuntimeProfileRequest,
    authorization: str | None = Header(default=None),
    accept_language: str | None = Header(default=None),
) -> ApiResponse:
    """Issue an authenticated, short-lived Runtime Profile for Electron main only."""
    tenant_id, user_id, user = await _identity(authorization)
    preset_id = "code" if payload.local_workspace else "askai-desktop-native"
    await _require_desktop_preset_capability(tenant_id, user_id, preset_id, accept_language)
    await record_position_policy_event(
        tenant_id=tenant_id,
        user_id=user_id,
        action="capability.used",
        target="code_generation" if payload.local_workspace else "browser_automation",
    )
    try:
        await assert_quota_available(tenant_id, user)
        prepared = await dsh_runtime_application.require_desktop_bootstrap().prepare(
            tenant_id=tenant_id,
            user_id=user_id,
            model_instance_id=str(payload.model_id or "").strip() or None,
            requested_profile_version=str(payload.profile_version or "").strip() or None,
            # 两个 Electron 预设都在本地运行；上面的能力校验使用请求的预设。
            local_workspace=True,
        )
    except ProfileDependencyUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "runtime_profile_dependency_unavailable", "message": str(exc)},
            headers={"Retry-After": "5"},
        ) from exc
    except QuotaExceededError as exc:
        raise HTTPException(
            status_code=402,
            detail={"code": "quota_exhausted", "message": str(exc)},
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": "model_access_denied", "message": str(exc)},
        ) from exc
    except (LookupError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ApiResponse(code=0, message="ok", data={
        "profile_version": prepared.profile_version,
        "model_instance_id": prepared.model_instance_id,
        "model_profile": prepared.model_profile,
    })


@router.post("/desktop/dsh/capability-check", response_model=ApiResponse)
async def desktop_code_capability_check(
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    tenant_id, user_id, _ = await _identity(authorization)
    await _require_code_capability(tenant_id, user_id)
    return ApiResponse(code=0, message="ok", data={"allowed": True})


@router.post("/desktop/dsh/native-sessions/commit", response_model=ApiResponse)
async def desktop_native_session_commit(
    payload: DesktopNativeSessionCommitRequest,
    authorization: str | None = Header(default=None),
    accept_language: str | None = Header(default=None),
) -> ApiResponse:
    tenant_id, user_id, _ = await _identity(authorization)
    await _require_desktop_preset_capability(
        tenant_id, user_id, "askai-desktop-native", accept_language
    )
    try:
        binding = await dsh_runtime_application.require_desktop_bindings().commit(
            tenant_id=tenant_id,
            user_id=user_id,
            identity=DesktopSessionIdentity(
                runtime_id=payload.runtime_id,
                kernel_session_id=payload.kernel_session_id,
                dsh_workspace_id="",
                profile_version=payload.profile_version,
                model_instance_id=payload.model_instance_id,
                device_id=payload.device_id,
                source_workspace_id="",
                preset_id="askai-desktop-native",
                execution_mode="local",
                worktree=False,
            ),
            title=payload.title,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ApiResponse(code=0, message="ok", data={
        "conversation_id": str(binding["conversation_id"]),
        "binding_id": str(binding["binding_id"]),
        "execution_location": "desktop",
        "preset_id": "askai-desktop-native",
    })


@router.post("/desktop/dsh/sessions/commit", response_model=ApiResponse)
async def desktop_session_commit(
    payload: DesktopSessionCommitRequest,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    tenant_id, user_id, _ = await _identity(authorization)
    await _require_code_capability(tenant_id, user_id)
    try:
        binding = await dsh_runtime_application.require_desktop_bindings().commit(
            tenant_id=tenant_id,
            user_id=user_id,
            identity=DesktopSessionIdentity(
                runtime_id=payload.runtime_id,
                kernel_session_id=payload.kernel_session_id,
                dsh_workspace_id=payload.dsh_workspace_id,
                profile_version=payload.profile_version,
                model_instance_id=payload.model_instance_id,
                device_id=payload.device_id,
                source_workspace_id=payload.source_workspace_id,
                git_branch=payload.git_branch,
                source_ref=payload.source_ref,
                base_commit=payload.base_commit,
                detached_head=payload.detached_head,
                execution_mode=payload.execution_mode,
                worktree=payload.worktree,
            ),
            title=payload.title,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ApiResponse(code=0, message="ok", data={
        "conversation_id": str(binding["conversation_id"]),
        "binding_id": str(binding["binding_id"]),
        "execution_location": "desktop",
        "preset_id": "code",
    })


@router.post("/desktop/dsh/sessions/{kernel_session_id}/git-state", response_model=ApiResponse)
async def desktop_git_state(
    kernel_session_id: str,
    payload: DesktopGitStateRequest,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    tenant_id, user_id, _ = await _identity(authorization)
    try:
        await dsh_runtime_application.require_desktop_bindings().update_git_state(
            tenant_id=tenant_id,
            user_id=user_id,
            device_id=payload.device_id,
            kernel_session_id=kernel_session_id,
            git_branch=payload.git_branch,
            head_commit=payload.head_commit,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ApiResponse(code=0, message="ok", data={"updated": True})


@router.post("/desktop/dsh/sessions/{kernel_session_id}/turns/start", response_model=ApiResponse)
async def desktop_turn_start(
    kernel_session_id: str,
    payload: DesktopTurnStartRequest,
    authorization: str | None = Header(default=None),
    accept_language: str | None = Header(default=None),
    x_desktop_after_cursor: int | None = Header(default=None, ge=-1),
) -> ApiResponse:
    tenant_id, user_id, _ = await _identity(authorization)
    if not payload.text.strip() and not payload.local_files:
        raise HTTPException(status_code=400, detail="Empty desktop turn")
    desktop_bindings = dsh_runtime_application.require_desktop_bindings()
    preset_id = "code"
    if hasattr(desktop_bindings, "binding_preset"):
        try:
            preset_id = await desktop_bindings.binding_preset(
                tenant_id=tenant_id,
                user_id=user_id,
                device_id=payload.device_id,
                kernel_session_id=kernel_session_id,
            )
        except (LookupError, ValueError):
            preset_id = "code"
    await _require_desktop_preset_capability(tenant_id, user_id, preset_id, accept_language)
    await _require_topic_admission(tenant_id=tenant_id, user_id=user_id, text=payload.text)
    try:
        data = await dsh_runtime_application.require_desktop_bindings().start_turn(
            **({"after_cursor": x_desktop_after_cursor} if isinstance(x_desktop_after_cursor, int) else {}),
            tenant_id=tenant_id, user_id=user_id, device_id=payload.device_id,
            kernel_session_id=kernel_session_id, text=payload.text,
            **({"local_files": [item.history_document() for item in payload.local_files]} if payload.local_files else {}),
            **({"reasoning_level": payload.reasoning_level} if payload.reasoning_level else {}),
            message_id=payload.message_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ApiResponse(code=0, message="ok", data=data)


@router.get("/desktop/dsh/sessions/{kernel_session_id}/artifact-binding", response_model=ApiResponse)
async def desktop_artifact_binding(
    kernel_session_id: str, device_id: str, authorization: str | None = Header(default=None),
    accept_language: str | None = Header(default=None),
) -> ApiResponse:
    tenant_id, user_id, _ = await _identity(authorization)
    try:
        data = await dsh_runtime_application.require_desktop_bindings().artifact_binding(
            tenant_id=tenant_id, user_id=user_id, device_id=device_id, kernel_session_id=kernel_session_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail={"code": "desktop_session_unavailable"}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail={"code": "device_mismatch"}) from exc
    await _require_desktop_preset_capability(tenant_id, user_id, data["preset_id"], accept_language)
    return ApiResponse(code=0, message="ok", data=data)


@router.get("/desktop/dsh/conversations/{conversation_id}/binding", response_model=ApiResponse)
async def desktop_conversation_binding(
    conversation_id: str,
    device_id: str,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    tenant_id, user_id, _ = await _identity(authorization)
    try:
        binding = await dsh_runtime_application.require_desktop_bindings().resolve(
            tenant_id=tenant_id, user_id=user_id, device_id=device_id,
            conversation_id=conversation_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if binding is None:
        return ApiResponse(code=0, message="ok", data=None)
    return ApiResponse(code=0, message="ok", data={
        "active_message_id": (binding.get("active_turn") or {}).get("message_id"),
        "active_status": (binding.get("active_turn") or {}).get("status"),
        "event_cursor": int(binding.get("event_cursor") or 0),
        "turn_after": ((binding.get("active_turn") or {}).get("turn_metadata") or {}).get("after_cursor"),
        "runtime_id": str(binding["runtime_id"]),
        "kernel_session_id": str(binding["kernel_session_id"]),
        "dsh_workspace_id": str(binding["dsh_workspace_id"]),
        "preset_id": "code",
        "profile_version": str(binding["profile_version"]),
        "model_instance_id": str(binding["model_instance_id"]),
        "conversation_id": str(binding["conversation_id"]),
        "binding_id": str(binding["binding_id"]),
        "source_workspace_id": str(binding.get("source_workspace_id") or ""),
        "git_branch": binding.get("git_branch"),
        "base_commit": binding.get("base_commit"),
        "worktree": bool(binding.get("worktree")),
    })


@router.post("/desktop/dsh/conversations/{conversation_id}/runtime", response_model=ApiResponse)
async def desktop_conversation_runtime_rebind(
    conversation_id: str,
    payload: DesktopRuntimeRebindRequest,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    tenant_id, user_id, _ = await _identity(authorization)
    bindings = dsh_runtime_application.require_desktop_bindings()
    try:
        await bindings.resolve(
            tenant_id=tenant_id, user_id=user_id, device_id=payload.device_id,
            conversation_id=conversation_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    # 共享会话守卫（plan todo 17）：会话仍有活跃参与者时拒绝把它重绑到个人
    # 桌面 runtime —— revoke 不会移除既有参与者，重绑后会让他们永久无法发送。
    participants = await SessionParticipantsRepository(get_db()).list(
        conversation_id, tenant_id=tenant_id
    )
    if participants:
        raise HTTPException(
            status_code=409, detail={"code": "session_shared_rebind_blocked"}
        )
    try:
        await bindings.rebind_runtime(
            tenant_id=tenant_id, user_id=user_id, device_id=payload.device_id,
            conversation_id=conversation_id, profile_version=payload.profile_version,
            runtime_id=payload.runtime_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ApiResponse(code=0, message="ok", data={"runtime_id": payload.runtime_id})


@router.post("/desktop/dsh/sessions/{kernel_session_id}/turns/events", response_model=ApiResponse)
async def desktop_turn_events(
    kernel_session_id: str,
    payload: DesktopTurnEventsRequest,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    tenant_id, user_id, _ = await _identity(authorization)
    await _require_code_capability(tenant_id, user_id)
    try:
        data = await dsh_runtime_application.require_desktop_bindings().project_events(
            tenant_id=tenant_id, user_id=user_id, device_id=payload.device_id,
            kernel_session_id=kernel_session_id, message_id=payload.message_id,
            events=payload.events,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ApiResponse(code=0, message="ok", data=data)


@router.post("/desktop/dsh/sessions/{kernel_session_id}/turns/cancel", response_model=ApiResponse)
async def desktop_turn_cancel(
    kernel_session_id: str,
    payload: DesktopTurnCancelRequest,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    tenant_id, user_id, _ = await _identity(authorization)
    try:
        data = await dsh_runtime_application.require_desktop_bindings().cancel_turn(
            tenant_id=tenant_id, user_id=user_id, device_id=payload.device_id,
            kernel_session_id=kernel_session_id, reason=payload.reason,
            **({"expected_message_id": payload.expected_message_id} if payload.expected_message_id else {}),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ApiResponse(code=0, message="ok", data=data)


async def _member_message(*, tenant_id: str, user_id: str, message_id: str) -> dict[str, Any] | None:
    """Resolve the polled message when the viewer is a conversation member.

    Membership = the conversation owner OR an active participant row
    (session-sharing plan todo 7; the owner never gets a participant row).
    Any other viewer - non-member, removed member, cross-tenant - cannot see
    the message at all, so every denial is a 404 at the caller (existence
    disclosure avoidance, pinned by todo 4's status matrix).
    """
    db = get_db()
    message = await ConversationRepository(db).message(
        message_id, tenant_id=tenant_id, user_id=user_id
    )
    if message is None:
        return None
    conversation_id = str(message.get("session_id") or "")
    if not is_valid_backend_id(conversation_id):
        return None
    session = await db.chat_sessions.find_one(
        {"_id": conversation_id, "tenant_id": tenant_id}
    )
    if session is None:
        return None
    if str(session.get("user_id") or "") == user_id:
        return message
    if await SessionParticipantsRepository(db).is_member(
        conversation_id, tenant_id=tenant_id, user_id=user_id
    ):
        return message
    return None


@router.get("/chat/messages/{message_id}/events", response_model=ApiResponse)
async def chat_message_events(
    message_id: str,
    after: int = 0,
    after_cursor: int | None = None,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    tenant_id, user_id, _ = await _identity(authorization)
    cursor = max(0, int(after if after_cursor is None else after_cursor))
    if await _member_message(tenant_id=tenant_id, user_id=user_id, message_id=message_id) is None:
        raise HTTPException(status_code=404, detail="message_not_found")
    try:
        data = await dsh_runtime_application.require_chat().snapshot(
            message_id,
            tenant_id=tenant_id,
            user_id=user_id,
            after_cursor=cursor,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="message_not_found") from exc
    return ApiResponse(code=0, message="ok", data=data)


async def _require_cancel_initiator(*, tenant_id: str, user_id: str, conversation_id: str) -> dict:
    """Session-sharing plan todo 15: cancel is initiator-only, enforced
    server-side BEFORE the approval-clearing call - require_tools()
    .cancel_conversation's ActiveCapabilityExecutions bridge cancels every
    in-flight execution for the conversation regardless of user, so a
    non-initiator member (the session owner included) must never reach it.
    Denials: 404 = cannot see (non-member, unknown/malformed id,
    cross-tenant - the todo-4 status matrix); 403 = can see but is not the
    run's initiator (a removed member included; a run with no recorded
    initiator fails closed).
    """
    db = get_db()
    try:
        conversation = await member_conversation(
            db,
            SessionParticipantsRepository(db),
            conversation_id,
            tenant_id=tenant_id,
            user_id=user_id,
        )
        assert_run_initiator(conversation, conversation_id=conversation_id, user_id=user_id)
        return conversation
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="session_not_found") from exc
    except CancelNotAllowedError as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": exc.code, "message": str(exc), "session_id": exc.conversation_id},
        ) from exc


@router.post("/chat/cancel", response_model=ApiResponse)
async def chat_cancel(
    payload: CancelRequest,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    tenant_id, user_id, _ = await _identity(authorization)
    # Session-sharing plan todo 15 (guard-before-try, T17's convention): the
    # initiator-only gate fires before the approval-clearing call, so a
    # non-initiator never reaches it.
    conversation = await _require_cancel_initiator(
        tenant_id=tenant_id, user_id=user_id, conversation_id=payload.session_id
    )
    try:
        active_id = str((conversation.get("active_run") or {}).get("message_id") or "")
        if payload.expected_message_id and active_id and active_id != payload.expected_message_id:
            raise CancelConflict("turn_changed")
        if (not active_id.startswith("desktop-msg-") and conversation.get("execution_location") != "desktop"
                and (active_id or not payload.expected_message_id)):
            await dsh_runtime_application.require_tools().cancel_conversation(
                tenant_id=tenant_id,
                user_id=user_id,
                conversation_id=payload.session_id,
            )
        cancelled = await dsh_runtime_application.require_chat().cancel(
            payload.session_id,
            tenant_id=tenant_id,
            user_id=user_id,
            **({"expected_message_id": payload.expected_message_id} if payload.expected_message_id else {}),
        )
    except CancelConflict as exc:
        raise HTTPException(status_code=409, detail={"code": str(exc)}) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="session_not_found") from exc
    except DshRuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "dsh_cancel_pending", "message": str(exc), "retryable": True},
        ) from exc
    return ApiResponse(code=0 if cancelled else 404, message="ok" if cancelled else "session_not_found")


@router.post("/chat/upload-image", response_model=ApiResponse)
async def upload_chat_image(
    user_id: str = Form(default=""),
    file: UploadFile = File(...),
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    _, authenticated_user_id, _ = await _identity(authorization)
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image uploads are supported")
    settings = get_settings()
    content = await read_upload_with_limit(file, max_bytes=settings.MAX_UPLOAD_IMAGE_BYTES, label="Image upload")
    uploader = AliyunOSSUploader()
    url, object_path = uploader.upload_bytes_with_path(
        content,
        user_id=authenticated_user_id,
        file_name=file.filename or "chat_image.bin",
        unique_upload=True,
        content_type=file.content_type,
    )
    return ApiResponse(code=0, message="success", data={
        "object_path": object_path,
        "url": url,
        "signed_url": uploader.sign_url(object_path),
        "filename": file.filename,
        "content_type": file.content_type,
        "size": len(content),
    })


@router.post("/chat/upload-document", response_model=ApiResponse)
async def upload_chat_document(
    user_id: str = Form(default=""),
    file: UploadFile = File(...),
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    tenant_id, authenticated_user_id, _ = await _identity(authorization)
    filename = str(file.filename or "chat_document.bin").strip() or "chat_document.bin"
    ext = os.path.splitext(filename)[1].lower()
    allowed_exts = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".txt", ".md", ".xlsx", ".xlsm", ".csv", ".tsv", ".xls", ".html", ".htm"}
    if ext not in allowed_exts:
        raise HTTPException(status_code=400, detail="Unsupported document type")
    settings = get_settings()
    content = await read_upload_with_limit(file, max_bytes=settings.MAX_UPLOAD_DOCUMENT_BYTES, label="Document upload")
    uploader = AliyunOSSUploader()
    url, object_path = uploader.upload_bytes_with_path(
        content,
        user_id=authenticated_user_id,
        file_name=filename,
        unique_upload=True,
        content_type=file.content_type,
    )
    await get_db().chat_uploads.update_one(
        {"_id": object_path},
        {"$set": {"user_id": authenticated_user_id, "tenant_id": tenant_id, "filename": filename, "size": len(content)}},
        upsert=True,
    )
    return ApiResponse(code=0, message="success", data={
        "object_path": object_path,
        "url": url,
        "signed_url": uploader.sign_url(object_path),
        "filename": filename,
        "content_type": file.content_type,
        "size": len(content),
    })
