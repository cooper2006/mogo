"""001 US1 runtime-side wiring: gate plan enforced on the tool-call path.

``run_gate_plan`` mounts the 019 ``build_gate_plan`` (the six-layer enablement
plan) onto the tool-call admission path, fail-closed when the audit layer is
skipped (floor breach) and auditing every resolution through the 001 sink.
"""

from __future__ import annotations

import asyncio

import pytest

from app.dsh_runtime import turn_admission
from app.dsh_runtime.turn_admission import GatePlan, run_gate_plan


def _patch(monkeypatch, events: list, *, decision: str = "allow") -> None:
    from app.core import db as db_module
    from app.dsh_runtime.hooks import integration as integration_module
    from app.dsh_runtime.hooks import store as store_module
    from app.services import gatekeeper_client as client_module

    # 纯逻辑用例：HookRuleStore 本身就是 fake，get_db 只被调用构造参数，
    # 打桩后无需本机配置 MONGODB_URI（否则 client 初始化即失败）。
    monkeypatch.setattr(db_module, "get_db", lambda: object(), raising=False)

    class _FakeStore:
        def __init__(self, db=None) -> None:
            pass

        async def rules_in_scope(self, **kwargs):
            return []

    async def _fake_audit(outcome, **kwargs):
        return None

    async def _capture(tenant_id, user_id, action, target, details=None):
        events.append((action, target, dict(details or {})))

    class _FakeGate:
        async def evaluate(self, **kwargs):
            if decision == "allow":
                return {"decision": "allow", "layer": "gatekeeper"}
            raise client_module.GateDeniedError(
                "rbac denied", layer="rbac", status_code=403
            )

    monkeypatch.setattr(store_module, "HookRuleStore", _FakeStore)
    monkeypatch.setattr(integration_module, "audit_hook_execution", _fake_audit)
    monkeypatch.setattr(turn_admission, "record_position_policy_event", _capture)
    # The 001 chain is reached over HTTP; stub it so wiring tests stay offline.
    monkeypatch.setattr(client_module, "gatekeeper_client", _FakeGate())


def test_run_gate_plan_thick_backend(monkeypatch) -> None:
    events: list = []
    _patch(monkeypatch, events)
    plan = asyncio.run(
        run_gate_plan(
            tenant_id="t1",
            user_id="u1",
            tool="browser",
            request={"harness_mode": "thick", "gatekeeper_ready": True},
        )
    )
    assert isinstance(plan, GatePlan)
    assert plan.backend == "gatekeeper"
    assert "audit" in plan.layers
    assert plan.audit_enabled is True
    # The resolution is audited through the 001 sink.
    assert ("gate.plan.resolved", "browser") in [(a, t) for (a, t, _d) in events]


def test_run_gate_plan_transition_backend_when_gatekeeper_not_ready(monkeypatch) -> None:
    events: list = []
    _patch(monkeypatch, events)
    plan = asyncio.run(
        run_gate_plan(
            tenant_id="t1",
            user_id="u1",
            tool="browser",
            request={"harness_mode": "thick", "gatekeeper_ready": False},
        )
    )
    assert plan.backend == "transition"


def test_run_gate_plan_thin_mode_drops_approval_and_quota_keeps_audit(monkeypatch) -> None:
    events: list = []
    _patch(monkeypatch, events)
    plan = asyncio.run(
        run_gate_plan(
            tenant_id="t1",
            user_id="u1",
            tool="browser",
            request={"harness_mode": "thin"},
        )
    )
    assert "audit" in plan.layers  # floor: audit never dropped
    assert "approval" in plan.skipped
    assert "quota" in plan.skipped
    assert plan.audit_enabled is True


def test_run_gate_plan_floor_breach_fails_closed(monkeypatch) -> None:
    """An explicit enabled list that drops audit must be rejected (FR-8 floor)."""
    events: list = []
    _patch(monkeypatch, events)
    # Force an audit-free layer set via the gate_adapter to confirm the floor guard.
    from app.harness_config import gate_adapter

    original_build = gate_adapter.build_gate_plan

    def _no_audit_build(**kwargs):
        plan = original_build(**kwargs)
        return gate_adapter.GatePlan(
            mode=plan.mode,
            layers=[name for name in plan.layers if name != "audit"],
            backend=plan.backend,
            audit_granularity=plan.audit_granularity,
            skipped_layers=list(plan.skipped_layers) + ["audit"],
            timeout_seconds=plan.timeout_seconds,
        )

    monkeypatch.setattr(gate_adapter, "build_gate_plan", _no_audit_build)
    with pytest.raises(PermissionError, match="审计层不可跳过"):
        asyncio.run(
            run_gate_plan(tenant_id="t1", user_id="u1", tool="browser", request={"harness_mode": "thick"})
        )


def test_admit_skill_selection_enforces_gate_plan_after_hook(monkeypatch) -> None:
    """The tool path runs the 001 gate plan after the PreToolUse hook passes."""
    from app.core import db as db_module
    from app.dsh_runtime.hooks import store as store_module
    from app.dsh_runtime.hooks import integration as integration_module

    events: list = []
    monkeypatch.setattr(db_module, "get_db", lambda: object(), raising=False)

    class _FakeStore:
        def __init__(self, db=None) -> None:
            pass

        async def rules_in_scope(self, **kwargs):
            return []

    async def _fake_audit(outcome, **kwargs):
        return None

    async def _capture(tenant_id, user_id, action, target, details=None):
        events.append((action, target, dict(details or {})))

    monkeypatch.setattr(store_module, "HookRuleStore", _FakeStore)
    monkeypatch.setattr(integration_module, "audit_hook_execution", _fake_audit)
    monkeypatch.setattr(turn_admission, "record_position_policy_event", _capture)

    from app.services import gatekeeper_client as client_module

    class _AllowGate:
        async def evaluate(self, **kwargs):
            return {"decision": "allow", "layer": "gatekeeper"}

    monkeypatch.setattr(client_module, "gatekeeper_client", _AllowGate())

    class _Policy:
        def allows_skill(self, skill_id: str) -> bool:
            return True

    async def _fake_resolve(self, tenant_id, user_id):
        return _Policy()

    async def _fake_require_skill(catalog, **kwargs):
        return "skill", {"_id": "sk-1"}

    monkeypatch.setattr(turn_admission.MongoEmployeePolicyResolver, "resolve", _fake_resolve)
    monkeypatch.setattr(turn_admission, "require_selected_skill", _fake_require_skill)

    selection = asyncio.run(
        turn_admission.admit_skill_selection(
            tenant_id="t1",
            user_id="u1",
            selected_skill_id="sk-1",
            tool="browser",
            request={"harness_mode": "thick", "gatekeeper_ready": True},
        )
    )
    assert selection.selected_skill_id == "sk-1"
    # The 001 gate plan resolution was audited on the tool path.
    assert ("gate.plan.resolved", "browser") in [(a, t) for (a, t, _d) in events]


def test_run_gate_plan_fails_closed_when_the_001_chain_denies(monkeypatch) -> None:
    """A non-allow verdict from the real 001 chain must deny the tool call."""
    events: list = []
    _patch(monkeypatch, events, decision="deny")
    with pytest.raises(PermissionError):
        asyncio.run(
            run_gate_plan(tenant_id="t1", user_id="u1", tool="browser", request={"harness_mode": "thick"})
        )
    assert any(action == "gate.denied" for (action, _t, _d) in events)


def test_run_gate_plan_fails_closed_when_the_gate_is_unreachable(monkeypatch) -> None:
    """Transport failure must deny (fail-closed), never silently allow."""
    from app.services import gatekeeper_client as client_module

    events: list = []
    _patch(monkeypatch, events)

    class _Boom:
        async def evaluate(self, **kwargs):
            raise client_module.GateDeniedError("门禁服务不可用（fail-closed）")

    monkeypatch.setattr(client_module, "gatekeeper_client", _Boom())
    with pytest.raises(PermissionError):
        asyncio.run(
            run_gate_plan(tenant_id="t1", user_id="u1", tool="browser", request={"harness_mode": "thick"})
        )


def test_run_gate_plan_exposes_the_redacted_request(monkeypatch) -> None:
    """001 FR-7: the redaction layer's output must reach the caller.

    The gate returns the (possibly) sanitised body; callers that forward a tool
    request must use it, or plaintext PII would still reach the backend.
    """
    from app.services import gatekeeper_client as client_module

    events: list = []
    _patch(monkeypatch, events)

    class _RedactingGate:
        async def evaluate(self, **kwargs):
            return {"decision": "allow", "layer": "gatekeeper", "request": {"note": "[REDACTED]"}}

    monkeypatch.setattr(client_module, "gatekeeper_client", _RedactingGate())
    plan = asyncio.run(
        run_gate_plan(
            tenant_id="t1",
            user_id="u1",
            tool="browser",
            request={"harness_mode": "thick", "note": "secret"},
        )
    )
    assert plan.redacted_request == {"note": "[REDACTED]"}


def test_admit_skill_selection_consumes_redacted_request(monkeypatch) -> None:
    """001 FR-7 修复：001 脱敏层产出的 redacted_request 必须被 admit 透传，
    否则"脱敏产出无消费方"、明文 PII 照常进入后端。"""
    from app.dsh_runtime.hooks import store as store_module
    from app.core import db as db_module
    from app.dsh_runtime.hooks import integration as integration_module
    from app.services import gatekeeper_client as client_module
    from app.dsh_runtime import turn_admission

    monkeypatch.setattr(db_module, "get_db", lambda: object(), raising=False)

    async def _fake_audit(outcome, **kwargs):
        return None

    async def _capture(tenant_id, user_id, action, target, details=None):
        pass

    class _FakeStore:
        def __init__(self, db=None) -> None:
            pass

        async def rules_in_scope(self, **kwargs):
            return []

    class _RedactingGate:
        async def evaluate(self, **kwargs):
            # 模拟 001 脱敏层把明文 PII 替换为脱敏后原文。
            return {
                "decision": "allow",
                "layer": "gatekeeper",
                "request": {"text": "请联系 138****0000", "selected_skill_id": "sk-1"},
            }

    monkeypatch.setattr(store_module, "HookRuleStore", _FakeStore)
    monkeypatch.setattr(integration_module, "audit_hook_execution", _fake_audit)
    monkeypatch.setattr(turn_admission, "record_position_policy_event", _capture)
    monkeypatch.setattr(client_module, "gatekeeper_client", _RedactingGate())

    class _Policy:
        def allows_skill(self, skill_id: str) -> bool:
            return True

    async def _fake_resolve(self, tenant_id, user_id):
        return _Policy()

    async def _fake_require_skill(catalog, **kwargs):
        return "skill", {"_id": "sk-1"}

    monkeypatch.setattr(turn_admission.MongoEmployeePolicyResolver, "resolve", _fake_resolve)
    monkeypatch.setattr(turn_admission, "require_selected_skill", _fake_require_skill)

    selection = asyncio.run(
        turn_admission.admit_skill_selection(
            tenant_id="t1",
            user_id="u1",
            selected_skill_id="sk-1",
            tool="browser",
            request={"harness_mode": "thick", "gatekeeper_ready": True, "text": "请联系 13812340000"},
        )
    )
    assert selection.redacted_request is not None
    assert selection.redacted_request["text"] == "请联系 138****0000"


def _capture_gate(monkeypatch, seen: dict, events: list) -> None:
    """Replace the gate stub with one that records the evaluated arguments."""
    from app.services import gatekeeper_client as client_module

    class _CaptureGate:
        async def evaluate(self, **kwargs):
            seen.update(kwargs)
            return {"decision": "allow", "layer": "gatekeeper"}

    _patch(monkeypatch, events)
    monkeypatch.setattr(client_module, "gatekeeper_client", _CaptureGate())


def test_admit_skill_selection_passes_resume_token_to_gatekeeper(monkeypatch) -> None:
    """A3：可选审批 token 经 admit -> run_gate_plan -> gatekeeper.evaluate 透传。"""
    events: list = []
    seen: dict = {}
    _capture_gate(monkeypatch, seen, events)
    asyncio.run(
        turn_admission.admit_skill_selection(
            tenant_id="t1",
            user_id="u1",
            selected_skill_id="",
            tool="dsh_turn",
            request={"harness_mode": "thick", "gatekeeper_ready": True},
            approval_token="resume-token-1",
            approval_action_id="approval-action-1",
        )
    )
    assert seen["approval_token"] == "resume-token-1"
    assert seen["approval_action_id"] == "approval-action-1"


def test_admit_skill_selection_without_token_keeps_legacy_behaviour(monkeypatch) -> None:
    """空 token 是缺省路径：链路打通但不制造 token，legacy/fail-closed 语义不变。"""
    events: list = []
    seen: dict = {}
    _capture_gate(monkeypatch, seen, events)
    selection = asyncio.run(
        turn_admission.admit_skill_selection(
            tenant_id="t1",
            user_id="u1",
            selected_skill_id="",
            tool="dsh_turn",
            request={"harness_mode": "thick", "gatekeeper_ready": True},
        )
    )
    assert seen["approval_token"] == ""
    assert seen["approval_action_id"] == ""
    assert selection.approval_ticket_id == ""
    assert ("gate.plan.resolved", "dsh_turn") in [(a, t) for (a, t, _d) in events]
