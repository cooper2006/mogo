"""Shared ASKAI admission for every server-side DSH turn.

009 T009：PreToolUse 钩子在 ``admit_skill_selection`` 之前执行（fail-closed）。
规则在调用时从 ``hook_rules`` 声明式存储读取（FR-4 即时生效）；无规则时行为
与原始 admission 路径完全一致（no-op）。命中或被拒绝的钩子执行经
``integration.audit_hook_execution`` 落 001 治理审计流（009 US2 / T011）。

001 运行时侧（US1）：工具调用在门禁链之前叠加 019 ``gate_adapter`` 的六层
启用计划（``build_gate_plan``）。当 001 gatekeeper 尚未就绪时走 019 的
transition 后端（挂载 approval_runtime + audit）；就绪后切回 gatekeeper
后端。审计层（第 6 层）在 thin 模式下保持打开，不得被跳过。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Optional

from app.dsh_runtime.profile.skills import MongoSkillCatalog
from app.dsh_runtime.profile.skills.resolver import require_selected_skill
from app.governance.audit import record_position_policy_event
from app.governance.position_policy import MongoEmployeePolicyResolver
from app.infrastructure.observability.config import log_print
from app.product.resource_access import resource_is_allowed
from app.dsh_runtime.profile.skills.execution_access import skill_execution_is_allowed
from app.dsh_runtime.profile.plugin_skill_selection import PREFIX as PLUGIN_SKILL_PREFIX, require_plugin_skill
from app.dsh_runtime.profile.plugin_command_selection import PREFIX as PLUGIN_COMMAND_PREFIX, require_plugin_command


@dataclass(frozen=True)
class TurnSkillSelection:
    selected_skill_id: str | None = None
    selected_writing_skill_id: str | None = None
    selected_command_id: str | None = None
    #: 061 R-6：本轮经 gate 消费放行的审批票据（kernel 路由），供执行侧
    #: 回执写入 ``ActionReceipt.ticket_id``；无审批/宽限期为空串。
    approval_ticket_id: str = ""
    # 001 FR-7：001 脱敏层产出的已脱敏请求体。调用方（dsh_chat）必须以它替换明文
    # 原文再送后续处理，否则脱敏产物无消费方、明文 PII 照常进入后端（001 审计
    # "产出无消费方" 缺陷，2026-10-03 修复）。
    redacted_request: Optional[dict[str, Any]] = None


@dataclass(frozen=True)
class PreToolUseGate:
    """009 PreToolUse 钩子的 fail-closed 判定结果。"""

    allowed: bool
    denied_reason: str = ""
    denied_rule_type: str = ""
    denied_scope: str = ""


#: Per-tenant cache of the in-scope rule documents served to
#: :func:`run_pre_tool_use` (value: ``(expires_at, documents)``).
#:
#: Two invariants matter here:
#:
#: 1. **Bounded.** The cache is keyed by tenant, so without eviction every tenant
#:    that ever calls a tool leaks an entry for the process lifetime. We cap the
#:    size and evict the oldest expiry first.
#: 2. **Invalidated on write.** Spec 009 FR-4 requires "规则变更即时生效（下一工具
#:    调用即按新规则求值）". A bare TTL cannot honour that — a rule change would be
#:    invisible for up to one TTL. ``HookRuleStore`` mutations therefore call
#:    :func:`invalidate_rule_source_cache` through the invalidator registry, so a
#:    change is visible on the very next tool call. The TTL remains only as a
#:    belt-and-braces refresh for out-of-band writers.
_RULE_SOURCE_CACHE: dict[str, tuple[float, list]] = {}
_RULE_SOURCE_CACHE_TTL = 2.0
#: Hard cap on cached tenants; keeps a many-tenant deployment bounded.
_RULE_SOURCE_CACHE_MAX = 512


def invalidate_rule_source_cache(tenant_id: str = "") -> None:
    """Drop cached rules so the next tool call re-reads them (009 FR-4)."""
    if tenant_id:
        _RULE_SOURCE_CACHE.pop(tenant_id, None)
    else:
        _RULE_SOURCE_CACHE.clear()


def _cache_rule_source(tenant_id: str, documents: list) -> None:
    """Store a tenant's rule documents, evicting the oldest entries if full."""
    if len(_RULE_SOURCE_CACHE) >= _RULE_SOURCE_CACHE_MAX and tenant_id not in _RULE_SOURCE_CACHE:
        # Evict the soonest-to-expire entry; ties broken by insertion order.
        oldest = min(_RULE_SOURCE_CACHE.items(), key=lambda kv: kv[1][0])[0]
        _RULE_SOURCE_CACHE.pop(oldest, None)
    _RULE_SOURCE_CACHE[tenant_id] = (time.monotonic() + _RULE_SOURCE_CACHE_TTL, documents)


def _register_cache_invalidation() -> None:
    """Wire the store's invalidator registry to this module's cache."""
    try:
        from app.dsh_runtime.hooks.store import register_rule_cache_invalidator

        register_rule_cache_invalidator(invalidate_rule_source_cache)
    except Exception as exc:  # noqa: BLE001 — degrade to TTL-only, never block the gate
        log_print(
            f"[dsh_runtime.turn_admission] cache invalidator registration "
            f"failed, degrading to TTL-only: {exc}",
            flush=True,
        )


_register_cache_invalidation()


async def run_pre_tool_use(
    *,
    tenant_id: str,
    user_id: str,
    tool: str,
    request: Optional[dict[str, Any]] = None,
    session_id: str = "",
) -> Optional[PreToolUseGate]:
    """PreToolUse gate（009 T009）。

    求值声明式规则；无匹配规则返回 ``None``（admission 不变）。任一 deny /
    解析失败（fail-closed）返回带拒绝原因的门禁，钩子执行同时落 001 审计。
    本函数即 009 生产接线入口：``dsh_chat`` 在技能选择前调用它。
    """
    # 规则源带短 TTL 缓存（2s）：工具执行是热路径，每次调用都查一次
    # ``hook_rules`` 集合既拖慢每次调用，也让无规则租户的工具网关强依赖 Mongo
    # （009 修复，2026-10-03）。规则变更在 TTL 内生效——spec 的"即时生效"
    # 在 2s 传播窗口内近似成立；负缓存防止空租户反复查库。
    cache = _RULE_SOURCE_CACHE.get(tenant_id)
    if cache is not None and cache[0] > time.monotonic():
        raw_rules = [d.as_document() for d in cache[1]]
    else:
        from app.core.db import get_db
        from app.dsh_runtime.hooks.store import HookRuleStore

        documents = await HookRuleStore(get_db()).rules_in_scope(
            tool=tool, session_id=session_id, tenant_id=tenant_id
        )
        raw_rules = [d.as_document() for d in documents]
        _cache_rule_source(tenant_id, documents)

    if not raw_rules:
        return None
    from app.dsh_runtime.hooks.integration import audit_hook_execution

    # 009 FR-3 / FR-13：用 guard 包装规则求值，超时或延迟预算超限均 fail-closed。
    # run_hooks_within_budget 内部调用 evaluate_with_fail_closed（T017），
    # 任何异常/解析失败均拒绝调用（FR-3），同时共享 5s 延迟预算（FR-13）。
    # FR-3：用 asyncio.wait_for 实现硬超时，超时则 fail-closed。
    from app.dsh_runtime.hooks.guard import run_hooks_within_budget, fail_closed_outcome
    from app.dsh_runtime.hooks.timeout import DEFAULT_HOOK_TIMEOUT_SECONDS
    import asyncio

    try:
        outcome = await asyncio.wait_for(
            asyncio.to_thread(run_hooks_within_budget, tool, request or {}, raw_rules=raw_rules),
            timeout=DEFAULT_HOOK_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        outcome = fail_closed_outcome("钩子执行超时（FR-3），fail-closed 拒绝")
    await audit_hook_execution(outcome, tenant_id=tenant_id, user_id=user_id, tool=tool)
    if outcome.allowed:
        return None
    return PreToolUseGate(
        allowed=False,
        denied_reason=outcome.reason,
        denied_rule_type=getattr(outcome, 'rule_type', ''),
        denied_scope=getattr(outcome, 'scope', ''),
    )


@dataclass(frozen=True)
class GatePlan:
    """001 运行时侧（US1）：工具调用在门禁链之前求值的 019 层启用计划。

    把 019 ``build_gate_plan`` 的六层启用集真正挂到 admission 工具路径上。
    审计层（第 6 层）受 floor 约束在 thin 模式下仍必须开启，否则计划被
    ``assert_floor_intact`` 拒绝（fail-closed）。
    """

    backend: str
    layers: tuple[str, ...]
    audit_enabled: bool
    skipped: tuple[str, ...]
    #: 061 R-6：gate 消费成功点透传的审批票据身份。``approval_route`` 为
    #: ``kernel``（内核判权消费）时 ``ticket_id`` 必须非空，执行侧回执据此落
    #: ``ActionReceipt.ticket_id``（A4 链路）；``legacy`` 为翻开关宽限期兜底路由。
    ticket_id: str = ""
    approval_route: str = ""
    #: The tool request body as returned by 001's redaction layer (may be sanitised).
    #: Callers that forward a tool request must use this instead of the raw body,
    #: otherwise plaintext PII still reaches the backend (001 FR-7).
    redacted_request: Optional[dict[str, Any]] = None


def _resolve_gate_plan(tool: str, request: Optional[dict[str, Any]]) -> GatePlan:
    """Build the 001/019 gate plan for a tool call (001 US1 运行时侧接线)。

    后端选择沿用 019 ``backend_for``：001 gatekeeper 就绪 → ``gatekeeper``，
    否则走 transition 后端（approval_runtime + audit）。审计层永远保留。
    """
    from app.harness_config.gate_adapter import backend_for, build_gate_plan, GATEKEEPER_READY

    payload = request or {}
    mode = str(payload.get("harness_mode") or "thick")
    gatekeeper_ready = bool(payload.get("gatekeeper_ready"))
    plan = build_gate_plan(
        mode=mode,
        audit_granularity=str(payload.get("audit_granularity") or ""),
        backend=backend_for(gatekeeper_ready),
    )
    return GatePlan(
        backend=plan.backend,
        layers=tuple(plan.layers),
        audit_enabled=plan.audit_enabled(),
        skipped=tuple(plan.skipped_layers),
    )


async def run_gate_plan(
    *,
    tenant_id: str,
    user_id: str,
    tool: str,
    request: Optional[dict[str, Any]] = None,
    session_id: str = "",
    approval_token: str = "",
    approval_action_id: str = "",
) -> GatePlan:
    """001 US1 运行时侧：把 001 六层链真正作用于员工侧工具调用路径。

    求值 019 ``build_gate_plan``（``assert_floor_intact`` 校验）并落审计；
    然后**真实调用 admin-api 的 001 六层链**（``gatekeeper.evaluate``，经内部
    HTTP 端点，单一实现来源），非 ALLOW 一律 fail-closed 抛 ``PermissionError``。
    审计层被意外跳过（floor 违规）同样 fail-closed。
    """
    plan = _resolve_gate_plan(tool, request)
    await record_position_policy_event(
        tenant_id=tenant_id,
        user_id=user_id,
        action="gate.plan.resolved",
        target=tool,
        details={
            "backend": plan.backend,
            "layers": list(plan.layers),
            "audit_enabled": plan.audit_enabled,
            "skipped": list(plan.skipped),
        },
    )
    if not plan.audit_enabled:
        raise PermissionError("门禁计划违反 floor（审计层不可跳过），已 fail-closed 拒绝")

    # 001 真实执法：六层链在 admin-api，经内部端点调用；失败/拒绝均 fail-closed。
    # Access the singleton through its module so it stays swappable (tests / future
    # in-process backend) instead of binding the object at import time.
    from app.services import gatekeeper_client as gate_module

    try:
        gate_result = await gate_module.gatekeeper_client.evaluate(
            tool=tool,
            tenant_id=tenant_id,
            user_id=user_id,
            request=dict(request or {}),
            session_id=session_id,
            approval_token=approval_token,
            approval_action_id=approval_action_id,
            harness_mode=str((request or {}).get("harness_mode") or "thick"),
        )
    except gate_module.GateDeniedError as exc:
        await record_position_policy_event(
            tenant_id=tenant_id,
            user_id=user_id,
            action="gate.denied",
            target=tool,
            details={"layer": exc.layer, "reason": exc.reason, "status_code": exc.status_code},
        )
        raise PermissionError(f"001 门禁拒绝：{exc.reason}") from exc
    except Exception as exc:  # 传输层以外的意外错误也应 fail-closed
        raise PermissionError(f"001 门禁不可用（fail-closed）：{exc}") from exc
    redacted = gate_result.get("request") if isinstance(gate_result, dict) else None
    detail = gate_result.get("detail") if isinstance(gate_result, dict) else None
    detail = detail if isinstance(detail, dict) else {}
    # 061 R-6 / SC-2（OQ3=A）：kernel 路由的消费放行必须携带 ticket_id；
    # 缺失即拒（fail-closed，错误码 approval.receipt_ticket_missing）。legacy
    # 宽限期路由与无票据 fresh allow 不强制，路径与现状一致。
    approval_route = str(detail.get("approval_route") or "")
    ticket_id = str(detail.get("ticket_id") or "")
    if approval_route == "kernel" and not ticket_id:
        raise PermissionError(
            "001 门禁拒绝：经审批放行的执行缺少审批票据（approval.receipt_ticket_missing）"
        )
    if isinstance(redacted, dict) or approval_route or ticket_id:
        from dataclasses import replace as _replace

        plan = _replace(
            plan,
            **({"redacted_request": redacted} if isinstance(redacted, dict) else {}),
            ticket_id=ticket_id,
            approval_route=approval_route,
        )
    return plan


async def admit_skill_selection(
    *,
    tenant_id: str,
    user_id: str,
    selected_skill_id: str | None,
    tool: str = "",
    request: Optional[dict[str, Any]] = None,
    session_id: str = "",
    approval_token: str = "",
    approval_action_id: str = "",
) -> TurnSkillSelection:
    """Authorize one opaque control-plane Skill id before Profile execution.

    009 T009：当调用方声明了 ``tool``（工具调用语义）时，先过 PreToolUse
    声明式钩子门禁（fail-closed）；被拒直接抛 ``PermissionError``，不进入
    岗位技能策略求值。无 ``tool`` 时与原路径完全一致（no-op）。

    001 US1 运行时侧：钩子通过后，再把 001 六层启用计划（019
    ``build_gate_plan``）挂到工具路径上——审计层受 floor 约束必须开启，
    计划求值与门禁事件同落 001 审计流。
    """
    if tool:
        gate = await run_pre_tool_use(
            tenant_id=tenant_id,
            user_id=user_id,
            tool=tool,
            request=request,
            session_id=session_id,
        )
        if gate is not None:
            await record_position_policy_event(
                tenant_id=tenant_id,
                user_id=user_id,
                action="hook.denied",
                target=tool,
                details={
                    "reason": gate.denied_reason,
                    "rule_type": gate.denied_rule_type,
                    "scope": gate.denied_scope,
                },
            )
            raise PermissionError(f"钩子规则拒绝工具调用：{gate.denied_reason}")
        # 001 运行时侧：钩子放行后再走 001/019 六层启用计划门禁（审计层强制）。
        gate_plan = await run_gate_plan(
            tenant_id=tenant_id,
            user_id=user_id,
            tool=tool,
            request=request,
            session_id=session_id,
            approval_token=approval_token,
            approval_action_id=approval_action_id,
        )
        redacted_request = gate_plan.redacted_request
        approval_ticket_id = gate_plan.ticket_id
    else:
        redacted_request = None
        approval_ticket_id = ""

    selected = str(selected_skill_id or "").strip()
    if not selected:
        return TurnSkillSelection(redacted_request=redacted_request, approval_ticket_id=approval_ticket_id)
    if selected.startswith(PLUGIN_COMMAND_PREFIX):
        await require_plugin_command(tenant_id=tenant_id, user_id=user_id, selected_id=selected)
        await record_position_policy_event(
            tenant_id=tenant_id, user_id=user_id,
            action="capability.used", target="plugin_command",
            details={"command_id": selected},
        )
        return TurnSkillSelection(
            selected_command_id=selected,
            redacted_request=redacted_request,
            approval_ticket_id=approval_ticket_id,
        )
    if selected.startswith(PLUGIN_SKILL_PREFIX):
        await require_plugin_skill(tenant_id=tenant_id, user_id=user_id, selected_id=selected)
        await record_position_policy_event(
            tenant_id=tenant_id, user_id=user_id,
            action="capability.used", target="plugin_skill",
            details={"skill_id": selected},
        )
        return TurnSkillSelection(
            selected_skill_id=selected,
            redacted_request=redacted_request,
            approval_ticket_id=approval_ticket_id,
        )
    if not await resource_is_allowed(
        "skill", main_id=tenant_id, user_id=user_id, resource_id=selected.removeprefix("org_skill:")
    ):
        await record_position_policy_event(
            tenant_id=tenant_id, user_id=user_id,
            action="capability.denied", target="skill",
            details={"skill_id": selected},
        )
        raise PermissionError("该 Skill 未向当前用户开放")
    # 051 FR-002：员工边界与 006 岗位策略取交集——员工白名单外 Skill 拒绝（取交集，
    # 任一拒绝即拒绝；不实现为「员工白名单绕过岗位门禁」）。
    from app.employees.boundary import enforce_employee_skill_boundary

    if not await enforce_employee_skill_boundary(
        tenant_id=tenant_id,
        user_id=user_id,
        session_id=session_id,
        selected_skill_id=selected,
    ):
        raise PermissionError("该员工未开通此 Skill")
    policy = await MongoEmployeePolicyResolver().resolve(tenant_id, user_id)
    if not policy.allows_skill(selected):
        await record_position_policy_event(
            tenant_id=tenant_id,
            user_id=user_id,
            action="capability.denied",
            target="skill",
            details={"skill_id": selected},
        )
        raise PermissionError("当前岗位未开通该 Skill")
    kind, row = await require_selected_skill(
        MongoSkillCatalog(MongoEmployeePolicyResolver()),
        skill_id=selected,
        tenant_id=tenant_id,
        user_id=user_id,
    )
    if kind == "skill" and not await skill_execution_is_allowed(
        row=row, tenant_id=tenant_id, user_id=user_id,
    ):
        raise PermissionError("Selected Skill requires an execution capability unavailable to this user")
    await record_position_policy_event(
        tenant_id=tenant_id,
        user_id=user_id,
        action="capability.used",
        target="skill",
        details={"skill_id": selected},
    )
    if tool:
        # 009 US2：钩子通过也落 001 审计（与拒绝事件对称，100% 覆盖）
        await record_position_policy_event(
            tenant_id=tenant_id,
            user_id=user_id,
            action="hook.executed",
            target=tool,
            details={"skill_id": selected, "reason": "hooks passed"},
        )
    if kind == "writing_style":
        return TurnSkillSelection(selected_writing_skill_id=selected, redacted_request=redacted_request, approval_ticket_id=approval_ticket_id)
    return TurnSkillSelection(selected_skill_id=selected, redacted_request=redacted_request, approval_ticket_id=approval_ticket_id)
