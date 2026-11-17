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
    from app.services import gatekeeper_client as client_module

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
