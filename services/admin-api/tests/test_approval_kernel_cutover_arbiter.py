"""061 — kernel-as-arbiter branch tests for the production approval path.

Covers spec 061 US2 (flag branches in ``ApprovalLayer.evaluate`` and the
``/internal/gatekeeper/approvals/decide`` endpoint) and the ratified decisions:

* OQ1=A — when ``APPROVAL_KERNEL_ENABLED`` is on, the kernel is the sole
  tool-approval arbiter (issue + decide + consume all land in
  ``approval_tickets``; FR-9 co-sign is carried by ``required_approvals``).
* OQ2=A — dual-route consumption: a resume tries the kernel first and falls
  back to the legacy registry only on ``ApprovalNotFoundError`` (grace window);
  a kernel Conflict/ActorMismatch is fail-closed with no fallback.
* OQ3=A — with the flag off, every branch must behave exactly as before
  (legacy collections untouched by the kernel).

All comments and identifiers in admin-api tests are English by convention.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.governance.gatekeeper import GateContext, GateDecision
from app.governance.layers import approval as approval_module
from app.governance.layers.approval import ApprovalLayer, ApprovalRegistry

KERNEL_COLLECTION = "approval_tickets"
LEGACY_COLLECTION = "gate_approvals"


# ── minimal Mongo-subset fake shared by the legacy registry and the kernel ──
class _Result:
    def __init__(self, modified=0):
        self.modified_count = modified


def _matches(doc: dict, query: dict) -> bool:
    for key, cond in query.items():
        if key == "$or":
            # Mongo $or：任一分支整体命中即可（decide() 的 CAS 过滤条件
            # 对老文档可能缺 approvals 键，会带 $or）。
            if not any(_matches(doc, sub) for sub in cond):
                return False
            continue
        value = doc.get(key)
        if isinstance(cond, dict):
            if "$exists" in cond and bool(cond["$exists"]) != (key in doc):
                return False
            if "$in" in cond and value not in cond["$in"]:
                return False
            if "$lt" in cond and not (value is not None and value < cond["$lt"]):
                return False
            if "$ne" in cond and value == cond["$ne"]:
                return False
            if not any(op.startswith("$") for op in cond) and value != cond:
                return False
        elif value != cond:
            return False
    return True


class _Cursor:
    def __init__(self, rows):
        self._rows = rows

    async def to_list(self, length=None):
        return [dict(r) for r in self._rows]


class FakeCollection:
    def __init__(self) -> None:
        self.docs: list[dict] = []

    async def insert_one(self, doc):
        row = dict(doc)
        row.setdefault("_id", uuid.uuid4().hex)
        self.docs.append(row)

    async def find_one(self, flt):
        for row in self.docs:
            if _matches(row, flt):
                return dict(row)
        return None

    def find(self, flt=None, projection=None):
        return _Cursor([r for r in self.docs if _matches(r, flt or {})])

    async def update_one(self, flt, update):
        for row in self.docs:
            if _matches(row, flt):
                row.update(dict(update.get("$set") or {}))
                for k, v in dict(update.get("$inc") or {}).items():
                    row[k] = int(row.get(k) or 0) + v
                return _Result(1)
        return _Result(0)

    def sort(self, *a, **k):
        return self

    def limit(self, n):
        return self


class FakeDB:
    def __init__(self) -> None:
        self.colls: dict[str, FakeCollection] = {}

    def __getitem__(self, name):
        return self.colls.setdefault(name, FakeCollection())


@pytest.fixture
def db(monkeypatch):
    fake = FakeDB()
    monkeypatch.setattr("app.core.db.get_db", lambda: fake, raising=False)
    return fake


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setenv("APPROVAL_KERNEL_ENABLED", "true")


@pytest.fixture
def flag_off(monkeypatch):
    monkeypatch.delenv("APPROVAL_KERNEL_ENABLED", raising=False)
    monkeypatch.delenv("MOGO_FLAG_APPROVAL_KERNEL_ENABLED", raising=False)


def _ctx(action_id: str = "sess-1", token: str = "") -> GateContext:
    annotations: dict = {}
    if token:
        annotations["approval_token"] = token
        annotations["approval_action_id"] = action_id
    return GateContext(
        tool="browser.click", tenant_id="t1", user_id="u1", session_id=action_id,
        risk_level="R2", autonomy_level="L2", annotations=annotations,
    )


def _force_require_approval(monkeypatch):
    import app.governance.risk as risk_mod

    async def _matrix(*, level: str, risk: str) -> str:
        return "require_approval"

    monkeypatch.setattr(risk_mod, "matrix_decision", _matrix)


def _issue_kernel_ticket(db, *, action_id="sess-1", tenant="t1", actor="u1",
                         approver="", required=1, deadline=None):
    from app.common.approval_kernel import ApprovalKernel, ApprovalSource

    kernel = ApprovalKernel(db=db, audit_db=db)
    ticket = asyncio.run(kernel.issue(
        source=ApprovalSource.TOOL, source_id=action_id, tenant_id=tenant,
        actor_id=actor, approver_id=approver,
        deadline=deadline or datetime.now(timezone.utc) + timedelta(minutes=5),
        required_approvals=required,
    ))
    return kernel, ticket


# ── flag OFF: legacy behaviour is untouched (OQ3=A byte-identical) ─────
def test_flag_off_fresh_uses_legacy_only(monkeypatch, db, flag_off):
    _force_require_approval(monkeypatch)
    layer = ApprovalLayer()
    verdict = asyncio.run(layer.evaluate(_ctx()))
    assert verdict.decision is GateDecision.REQUIRE_APPROVAL
    assert "ticket_id" not in verdict.detail
    assert verdict.detail["action_id"] == "sess-1"
    assert db[LEGACY_COLLECTION].docs and not db[KERNEL_COLLECTION].docs


def test_flag_off_resume_consumes_legacy(monkeypatch, db, flag_off):
    token = asyncio.run(ApprovalRegistry(db).issue(
        action_id="sess-1", tenant_id="t1", user_id="u1", tool="browser.click"))
    assert asyncio.run(ApprovalRegistry(db).decide(
        action_id="sess-1", token=token, approved=True, actor="mgr"))
    verdict = asyncio.run(ApprovalLayer().evaluate(_ctx(token=token)))
    assert verdict.decision is GateDecision.ALLOW
    assert verdict.detail == {}  # historical shape: resume ALLOW carries no detail


# ── flag ON: kernel is the arbiter (OQ1=A) ─────────────────────────────
def test_flag_on_fresh_issues_into_kernel(monkeypatch, db, flag_on):
    _force_require_approval(monkeypatch)
    verdict = asyncio.run(ApprovalLayer().evaluate(_ctx()))
    assert verdict.decision is GateDecision.REQUIRE_APPROVAL
    ticket_id = verdict.detail.get("ticket_id")
    assert ticket_id and verdict.detail.get("token")
    assert not db[LEGACY_COLLECTION].docs
    rows = db[KERNEL_COLLECTION].docs
    assert len(rows) == 1 and rows[0]["ticket_id"] == ticket_id
    assert rows[0]["approver_id"] == "" and rows[0]["state"] == "pending"


def test_flag_on_kernel_resume_round_trip(monkeypatch, db, flag_on):
    _force_require_approval(monkeypatch)
    verdict = asyncio.run(ApprovalLayer().evaluate(_ctx()))
    token = verdict.detail["token"]
    from app.common.approval_kernel import ApprovalKernel, ApprovalSource

    asyncio.run(ApprovalKernel(db=db, audit_db=db).decide(
        source=ApprovalSource.TOOL, source_id="sess-1", tenant_id="t1",
        token=token, actor_id="mgr", approved=True))

    resume = asyncio.run(ApprovalLayer().evaluate(_ctx(token=token)))
    assert resume.decision is GateDecision.ALLOW
    assert resume.detail["approval_route"] == "kernel"
    assert resume.detail["ticket_id"] == verdict.detail["ticket_id"]

    again = asyncio.run(ApprovalLayer().evaluate(_ctx(token=token)))
    assert again.decision is GateDecision.DENY  # exactly-once consume


def test_flag_on_kernel_co_sign_round_trip(monkeypatch, db, flag_on):
    kernel, ticket = _issue_kernel_ticket(db, approver="", required=2)
    from app.common.approval_kernel import ApprovalSource

    first = asyncio.run(kernel.decide(
        source=ApprovalSource.TOOL, source_id=ticket.source_id, tenant_id="t1",
        token=ticket.token, actor_id="mgr-a", approved=True))
    assert first.state.value == "pending"
    verdict = asyncio.run(ApprovalLayer().evaluate(_ctx(token=ticket.token)))
    assert verdict.decision is GateDecision.DENY  # not fully signed: no fallback
    second = asyncio.run(kernel.decide(
        source=ApprovalSource.TOOL, source_id=ticket.source_id, tenant_id="t1",
        token=ticket.token, actor_id="mgr-b", approved=True))
    assert second.state.value == "approved"
    resume = asyncio.run(ApprovalLayer().evaluate(_ctx(token=ticket.token)))
    assert resume.decision is GateDecision.ALLOW


def test_flag_on_dual_route_falls_back_for_legacy_ticket(monkeypatch, db, flag_on):
    # Grace-window ticket: created + approved purely in the legacy registry.
    token = asyncio.run(ApprovalRegistry(db).issue(
        action_id="sess-old", tenant_id="t1", user_id="u1", tool="browser.click"))
    assert asyncio.run(ApprovalRegistry(db).decide(
        action_id="sess-old", token=token, approved=True, actor="mgr"))
    verdict = asyncio.run(ApprovalLayer().evaluate(
        _ctx(action_id="sess-old", token=token)))
    assert verdict.decision is GateDecision.ALLOW
    assert verdict.detail["approval_route"] == "legacy"
    assert not db[KERNEL_COLLECTION].docs


def test_flag_on_kernel_conflict_does_not_fall_back(monkeypatch, db, flag_on):
    # Kernel ticket exists but is pending -> Conflict, no legacy fallback even
    # if a legacy-approved ticket with the same action_id were present.
    _kernel, ticket = _issue_kernel_ticket(db)
    legacy_token = asyncio.run(ApprovalRegistry(db).issue(
        action_id="sess-1", tenant_id="t1", user_id="u1", tool="browser.click"))
    asyncio.run(ApprovalRegistry(db).decide(
        action_id="sess-1", token=legacy_token, approved=True, actor="mgr"))
    verdict = asyncio.run(ApprovalLayer().evaluate(_ctx(token=ticket.token)))
    assert verdict.decision is GateDecision.DENY


# ── /decide endpoint branches ───────────────────────────────────────────
def _decide(action_id: str, token: str, *, approved=True, actor="mgr"):
    from app.api.routes import gatekeeper_internal as endpoint

    return endpoint.decide_gate_approval(
        endpoint.GateApprovalDecision(
            actionId=action_id, token=token, approved=approved, actor=actor),
        service_token="s3cret",
    )


@pytest.fixture(autouse=True)
def _service_token(monkeypatch):
    monkeypatch.setattr(settings, "backend_service_token", "s3cret", raising=False)


def test_decide_kernel_branch_approves_real_ticket(db, flag_on):
    kernel, ticket = _issue_kernel_ticket(db)
    result = asyncio.run(_decide(ticket.source_id, ticket.token))
    assert result["data"]["status"] == "approved"
    assert result["data"]["ticketId"] == ticket.ticket_id
    row = db[KERNEL_COLLECTION].docs[0]
    assert row["state"] == "approved"


def test_decide_kernel_branch_blocks_self_approval(db, flag_on):
    _kernel, ticket = _issue_kernel_ticket(db)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_decide(ticket.source_id, ticket.token, actor="u1"))
    assert exc.value.status_code == 403


def test_decide_kernel_partial_co_sign_reports_pending(db, flag_on):
    _kernel, ticket = _issue_kernel_ticket(db, approver="", required=2)
    result = asyncio.run(_decide(ticket.source_id, ticket.token, actor="mgr-a"))
    assert result["data"]["status"] == "pending"
    assert db[KERNEL_COLLECTION].docs[0]["state"] == "pending"


def test_decide_grace_falls_back_to_legacy(db, flag_on, monkeypatch):
    token = asyncio.run(ApprovalRegistry(db).issue(
        action_id="sess-old", tenant_id="t1", user_id="u1", tool="browser.click"))
    result = asyncio.run(_decide("sess-old", token))
    assert result["data"]["status"] == "approved"
    row = next(r for r in db[LEGACY_COLLECTION].docs if r["action_id"] == "sess-old")
    assert row["status"] == "approved"


def _async(value):
    async def _inner(*_a, **_k):
        return value

    return _inner()


def test_evaluate_endpoint_recovers_kernel_ticket_in_detail(db, flag_on, monkeypatch):
    """061 R-6: the all-allow aggregate verdict carries no layer detail, so the
    endpoint must recover ticket_id / approval_route from the approval layer's
    annotation for the chat-api receipt path."""
    from app.api.routes import gatekeeper_internal as endpoint
    from app.common.approval_kernel import ApprovalKernel, ApprovalSource
    from app.governance.gatekeeper import GateVerdict

    _kernel, ticket = _issue_kernel_ticket(db)
    asyncio.run(ApprovalKernel(db=db, audit_db=db).decide(
        source=ApprovalSource.TOOL, source_id="sess-1", tenant_id="t1",
        token=ticket.token, actor_id="mgr", approved=True))

    layer = ApprovalLayer()

    class _Chain:
        async def evaluate(self, tool, ctx):
            verdict = await layer.evaluate(ctx)
            assert verdict.decision is GateDecision.ALLOW
            # Mimic gatekeeper's aggregate: a fresh ALLOW verdict, empty detail.
            return GateVerdict(
                decision=GateDecision.ALLOW, layer="gatekeeper", reason="all layers passed")

    monkeypatch.setattr(endpoint, "gatekeeper", _Chain())
    monkeypatch.setattr(endpoint, "_resolve_roles", lambda *a, **k: _async([]))

    payload = endpoint.GateEvaluatePayload(
        tool="browser.click", tenantId="t1", userId="u1", sessionId="sess-1",
        approvalToken=ticket.token, approvalActionId="sess-1",
    )
    result = asyncio.run(endpoint.evaluate_gate(payload, service_token="s3cret"))
    detail = result["data"]["detail"]
    assert detail["ticket_id"] == ticket.ticket_id
    assert detail["approval_route"] == "kernel"
