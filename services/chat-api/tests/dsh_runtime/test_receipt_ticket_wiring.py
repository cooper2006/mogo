"""061 US3 / SC-2+A4：审批票据到动作回执的透传与强制（先红后绿）。

覆盖 R-6 回执链路的执行侧两环：
* ``run_gate_plan``：gate 消费成功点的 ``detail.ticket_id`` / ``approval_route``
  透传进 ``GatePlan``；kernel 路由的 ALLOW 缺 ticket_id 时 fail-closed，
  稳定错误码 ``approval.receipt_ticket_missing``（OQ3=A：仅 kernel 路由强制，
  legacy/无票据路径零改动）。
* ``action_history.record``：生产唯一回执写入方支持 ticket_id 落
  ``ActionReceipt.ticket_id``（构造级 turn 票据 + 调用级覆盖）。
"""

from __future__ import annotations

import asyncio
from copy import deepcopy

from app.dsh_runtime.turn_admission import GatePlan, run_gate_plan
from app.enterprise_capabilities.browser.engine.action_history import BrowserActionHistory
from app.enterprise_capabilities.browser.engine.agent_loop.protocol import Observation
from app.enterprise_capabilities.browser.engine.effect_verification.contracts import (
    EffectContract,
    EffectReceipt,
)
from app.governance.action_receipt import ActionReceipt


class FakeReceiptStore:
    def __init__(self) -> None:
        self.rows: list[ActionReceipt] = []

    async def upsert(self, receipt: ActionReceipt) -> ActionReceipt:
        self.rows = [r for r in self.rows if r.idempotency_key != receipt.idempotency_key]
        self.rows.append(deepcopy(receipt))
        return deepcopy(receipt)

    async def find_succeeded_by_business_key(self, key: str):
        rows = [r for r in self.rows if r.business_key == key and r.status == "succeeded"]
        return deepcopy(rows[-1]) if rows else None

    async def count_succeeded_by_business_key(self, key: str) -> int:
        return sum(1 for r in self.rows if r.business_key == key and r.status == "succeeded")


def observation(url: str = "https://example.test/posts/123") -> Observation:
    return Observation(url=url, title="A durable target", elements=[])


def contract(operation: str = "contribute") -> EffectContract:
    return EffectContract(
        action_name="commit",
        operation_family="custom_contribution",
        entity="current object",
        side_effect="external",
        is_commit=True,
        completes_goal=True,
        intended_operation=operation,
        intended_entity="current object",
        source="model",
        fingerprint={"confirmed_fill_hashes": [f"payload-{operation}"]},
    )


def confirmed(effect_contract: EffectContract) -> EffectReceipt:
    return EffectReceipt(
        contract_key=effect_contract.key(),
        status="confirmed_success",
        confidence=0.95,
        action_name=effect_contract.action_name,
        operation_family=effect_contract.operation_family,
        entity=effect_contract.entity,
        completes_goal=True,
    )


def _patch_gate(monkeypatch, data: dict) -> None:
    from app.core import db as db_module
    from app.services import gatekeeper_client as client_module

    # 纯逻辑用例：HookRuleStore 为 fake，get_db 仅用于构造参数，
    # 打桩避免依赖本机 MONGODB_URI。
    monkeypatch.setattr(db_module, "get_db", lambda: object(), raising=False)

    class _FakeGate:
        async def evaluate(self, **kwargs):
            return dict(data)

    monkeypatch.setattr(client_module, "gatekeeper_client", _FakeGate())


def _run(monkeypatch, data: dict) -> GatePlan:
    from app.dsh_runtime import turn_admission

    async def _noop(*a, **k):
        return None

    monkeypatch.setattr(turn_admission, "record_position_policy_event", _noop)
    _patch_gate(monkeypatch, data)
    return asyncio.run(run_gate_plan(
        tenant_id="t1", user_id="u1", tool="browser",
        request={"harness_mode": "thick", "gatekeeper_ready": True},
    ))


def test_kernel_route_ticket_id_reaches_gate_plan(monkeypatch):
    plan = _run(monkeypatch, {
        "decision": "allow", "layer": "gatekeeper",
        "detail": {"action_id": "s1", "ticket_id": "tk-1", "approval_route": "kernel"},
    })
    assert plan.ticket_id == "tk-1"
    assert plan.approval_route == "kernel"


def test_kernel_route_without_ticket_id_fails_closed(monkeypatch):
    from app.dsh_runtime import turn_admission

    async def _noop(*a, **k):
        return None

    monkeypatch.setattr(turn_admission, "record_position_policy_event", _noop)
    try:
        _run(monkeypatch, {
            "decision": "allow", "layer": "gatekeeper",
            "detail": {"approval_route": "kernel"},
        })
    except PermissionError as exc:
        assert "approval.receipt_ticket_missing" in str(exc)
    else:
        raise AssertionError("kernel 路由缺 ticket_id 必须 fail-closed 拒绝")


def test_plain_allow_path_unchanged(monkeypatch):
    plan = _run(monkeypatch, {"decision": "allow", "layer": "gatekeeper"})
    assert plan.ticket_id == ""
    assert plan.approval_route == ""


def test_legacy_route_within_grace_not_enforced(monkeypatch):
    plan = _run(monkeypatch, {
        "decision": "allow", "layer": "gatekeeper",
        "detail": {"action_id": "s1", "approval_route": "legacy"},
    })
    assert plan.ticket_id == ""
    assert plan.approval_route == "legacy"


def _history(store, *, ticket="tk-turn"):
    return BrowserActionHistory(
        actor_id="user-1", attempt_id="run-1", store=store,
        goal="commit", original_request="commit", lang="en",
        approval_ticket_id=ticket,
    )


def test_record_stamps_approval_ticket():
    async def _run_record():
        store = FakeReceiptStore()
        c = contract()
        hist = _history(store)
        await hist.preflight(contract=c, observation=observation())
        row = await hist.record(confirmed(c), observation())
        assert row is not None and row.ticket_id == "tk-turn"

        # 调用级覆盖优先于构造级默认
        c2 = contract(operation="contribute-other")
        hist2 = _history(store, ticket="tk-turn")
        await hist2.preflight(contract=c2, observation=observation("https://example.test/posts/999"))
        row2 = await hist2.record(
            confirmed(c2), observation("https://example.test/posts/999"), ticket_id="tk-call")
        assert row2 is not None and row2.ticket_id == "tk-call"

        # 未接审批的路径保持空串（开关关闭/无票据执行零改动）
        c3 = contract(operation="third")
        hist3 = BrowserActionHistory(
            actor_id="user-1", attempt_id="run-2", store=store,
            goal="commit", original_request="commit", lang="en",
        )
        await hist3.preflight(contract=c3, observation=observation("https://example.test/posts/777"))
        row3 = await hist3.record(confirmed(c3), observation("https://example.test/posts/777"))
        assert row3 is not None and row3.ticket_id == ""

    asyncio.run(_run_record())


def test_ticket_flows_from_selection_to_action_receipt_end_to_end(monkeypatch):
    """A4 e2e（全 mock）：gate ticket -> admit selection -> prepare_turn
    -> kernel turn_context -> browser output_spec -> ActionReceipt.ticket_id。
    """
    from types import SimpleNamespace

    from app.dsh_runtime import chat_service as chat_service_module
    from app.dsh_runtime import turn_admission as admission_module
    from app.dsh_runtime.chat_service import DshChatService
    from app.dsh_runtime.turn_admission import admit_skill_selection
    from app.dsh_runtime.turn_runner import kernel_turn_context
    from app.enterprise_capabilities.browser import service as browser_service
    from app.enterprise_capabilities.runtime.contracts import CapabilityExecutionContext

    # 1) 真实 admit_skill_selection：gate 消费放行返回 kernel 票据。
    async def _noop(*args, **kwargs):
        return None

    class _FakeStore:
        def __init__(self, db=None) -> None:
            pass

        async def rules_in_scope(self, **kwargs):
            return []

    from app.dsh_runtime.hooks import integration as integration_module
    from app.dsh_runtime.hooks import store as store_module

    monkeypatch.setattr(store_module, "HookRuleStore", _FakeStore)
    monkeypatch.setattr(integration_module, "audit_hook_execution", _noop)
    monkeypatch.setattr(admission_module, "record_position_policy_event", _noop)
    _patch_gate(monkeypatch, {
        "decision": "allow", "layer": "gatekeeper",
        "detail": {"ticket_id": "tk-e2e-1", "approval_route": "kernel"},
    })
    selection = asyncio.run(admit_skill_selection(
        tenant_id="t1", user_id="u1", selected_skill_id="", tool="dsh_turn",
        request={"harness_mode": "thick", "gatekeeper_ready": True},
    ))
    assert selection.approval_ticket_id == "tk-e2e-1"

    # 2) 真实 prepare_turn（依赖全 fake）：票据写入 turn_context。
    captured_turn_context: dict = {}

    class _Gate:
        async def require(self, **kwargs):
            return None

    class _Profiles:
        async def publish_model_profile(self, **kwargs):
            return SimpleNamespace(profile_version="pv-e2e", model_instance_id="model-e2e")

    class _Conversations:
        async def create(self, **kwargs):
            return {"_id": "conv-e2e"}

        async def append_message(self, **kwargs):
            return None

        async def mark_active_run(self, **kwargs):
            return None

    class _Coordinator:
        async def create_binding(self, **kwargs):
            return {"binding_id": "bind-e2e", "kernel_session_id": "ks-e2e", "execution_location": "server"}

    class _Bindings:
        async def claim_turn_authorized(self, *args, **kwargs):
            captured_turn_context.update(kwargs["turn_context"])
            return {"binding_id": "bind-e2e", "active_turn": {}, "conversation_id": "conv-e2e"}

    class _Runner:
        async def run(self, **kwargs):
            captured_turn_context.update(kwargs["turn_context"])
            return "completed"

    chat = object.__new__(DshChatService)
    chat._topic_admission = _Gate()
    chat._profiles = _Profiles()
    chat._conversations = _Conversations()
    chat._coordinator = _Coordinator()
    chat._bindings = _Bindings()
    chat._turn_runner = _Runner()
    chat._turn_events = None
    chat._tasks = {}
    chat._live_streams = {}
    chat._turn_outcomes = {}
    # 显式证明 chat 侧不依赖真实 DB。
    monkeypatch.setattr(chat_service_module, "get_db", lambda: object(), raising=False)
    asyncio.run(chat.prepare_turn(
        tenant_id="t1", user_id="u1", conversation_id=None, text="do it",
        model_instance_id="model-e2e", timezone_name="UTC", images=[], documents=[],
        approval_ticket_id=selection.approval_ticket_id,
    ))
    kernel_ctx = kernel_turn_context(captured_turn_context)
    assert kernel_ctx["approval_ticket_id"] == "tk-e2e-1"

    # 3) 真实 browser_task 一直到 CapabilityInputs 构造点：票据进 output_spec。
    class _Stop(Exception):
        pass

    captured_spec: dict = {}

    class _FakeInputs:
        def __init__(self, **kwargs):
            captured_spec.update(kwargs["output_spec"])
            raise _Stop()

    monkeypatch.setattr(browser_service, "CapabilityInputs", _FakeInputs)
    monkeypatch.setattr(browser_service.agent_registry, "get", lambda _user: object())
    monkeypatch.setattr(browser_service.egress_guard, "missing_target", _noop)
    ctx = CapabilityExecutionContext(
        tenant_id="t1", user_id="u1", conversation_id="conv-e2e",
        kernel_session_id="ks-e2e", profile_version="pv-e2e", action_id="act-e2e",
        turn_context={**kernel_ctx, "browser_resume": {"run_id": "run-e2e", "node_id": "node-e2e"}},
    )
    try:
        asyncio.run(browser_service.browser_task({"operation": "read", "objective": "x"}, ctx))
    except _Stop:
        pass
    assert captured_spec["approval_ticket_id"] == "tk-e2e-1"

    # 4) 执行侧构造 BrowserActionHistory -> ActionReceipt.ticket_id。
    async def _finish():
        store = FakeReceiptStore()
        hist = BrowserActionHistory(
            actor_id="u1", attempt_id="run-e2e", store=store,
            goal="commit", original_request="x", lang="en",
            approval_ticket_id=str(captured_spec.get("approval_ticket_id") or ""),
        )
        c = contract(operation="e2e")
        await hist.preflight(contract=c, observation=observation())
        row = await hist.record(confirmed(c), observation())
        assert row is not None and row.ticket_id == "tk-e2e-1"

    asyncio.run(_finish())
