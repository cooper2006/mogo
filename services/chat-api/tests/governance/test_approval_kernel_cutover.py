"""061 — 内核判权切换的内核侧能力单测（T001，先红后绿）。

覆盖 spec 061 的 R-3 / SC-4 / 落地口径补充：
* ``consume()``：仅 approved 可消费、恰好一次、请求人一致性、过期 fail-closed；
  未消费票据走 NotFound，已存在但状态不符走 Conflict（双路由只对 NotFound 兜底）。
* ``required_approvals > 1`` 会签：distinct 审批人计数达标才 approved、重复投票拒、
  单票否决即刻 denied（与 legacy ApprovalRegistry FR-9 语义同构）。
* 空 approver 语义：approver_id="" 的票据跳过 R-5 精确匹配（审批人由 /decide 端
  RBAC 决定），但申请人自批仍拒；非空 approver 保持严格匹配（既有测试不回归）。
* ``ApprovalState.CONSUMED`` 进 all 视图、不进 pending 视图，且不可再决策。
"""

from __future__ import annotations

import importlib.util
import sys
import types
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_SERVICE_ROOT = str(Path(__file__).resolve().parents[2])
if _SERVICE_ROOT not in sys.path:
    sys.path.insert(0, _SERVICE_ROOT)

_KERNEL_PATH = Path(_SERVICE_ROOT) / "app" / "governance" / "approval_kernel.py"
_spec = importlib.util.spec_from_file_location("approval_kernel_cutover_under_test", _KERNEL_PATH)
ak = importlib.util.module_from_spec(_spec)
sys.modules["approval_kernel_cutover_under_test"] = ak
_spec.loader.exec_module(ak)

ApprovalKernel = ak.ApprovalKernel
ApprovalSource = ak.ApprovalSource
ApprovalState = ak.ApprovalState
ApprovalConflictError = ak.ApprovalConflictError
ApprovalActorMismatchError = ak.ApprovalActorMismatchError
ApprovalNotFoundError = ak.ApprovalNotFoundError

FIXED_NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=timezone.utc)


class _Result:
    def __init__(self, modified_count: int = 0, inserted_id: str = "") -> None:
        self.modified_count = modified_count
        self.inserted_id = inserted_id


class _Cursor:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    async def to_list(self, length: int | None = None) -> list[dict]:
        rows = [dict(r) for r in self._rows]
        return rows[:length] if length else rows


def _matches(doc: dict, query: dict) -> bool:
    for key, cond in query.items():
        value = doc.get(key)
        if isinstance(cond, dict):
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


class FakeCollection:
    def __init__(self) -> None:
        self.docs: dict[str, dict] = {}
        self.before_update = None

    async def insert_one(self, doc: dict) -> _Result:
        row = dict(doc)
        row.setdefault("_id", uuid.uuid4().hex)
        self.docs[row["_id"]] = row
        return _Result(inserted_id=row["_id"])

    async def find_one(self, query: dict) -> dict | None:
        for row in self.docs.values():
            if _matches(row, query):
                return dict(row)
        return None

    def find(self, query: dict) -> _Cursor:
        return _Cursor([r for r in self.docs.values() if _matches(r, query)])

    async def update_one(self, flt: dict, update: dict) -> _Result:
        if self.before_update is not None:
            self.before_update(self.docs)
            self.before_update = None
        for _id, row in self.docs.items():
            if not _matches(row, flt):
                continue
            for k, v in dict(update.get("$set") or {}).items():
                row[k] = v
            for k, v in dict(update.get("$inc") or {}).items():
                row[k] = int(row.get(k) or 0) + v
            for k in list(update.get("$unset") or {}):
                row.pop(k, None)
            self.docs[_id] = row
            return _Result(modified_count=1)
        return _Result(modified_count=0)


class FakeDB:
    def __init__(self) -> None:
        self._colls: dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        return self._colls.setdefault(name, FakeCollection())


@pytest.fixture
def env():
    db = FakeDB()
    clock = lambda: FIXED_NOW  # noqa: E731
    kernel = ApprovalKernel(db=db, audit_db=db, clock=clock)
    return types.SimpleNamespace(
        db=db, kernel=kernel, tickets=db[ak.TICKETS_COLLECTION],
        events=db[ak.GATE_EVENTS_COLLECTION], clock=clock,
    )


def _future(**kw) -> datetime:
    return FIXED_NOW + timedelta(**kw)


async def _issue(env, *, source=ApprovalSource.TOOL, source_id="act-1", tenant="t-1",
                 actor="requester-1", approver="approver-1", deadline=None, **extra):
    return await env.kernel.issue(
        source=source, source_id=source_id, tenant_id=tenant, actor_id=actor,
        approver_id=approver, deadline=deadline or _future(minutes=5), **extra,
    )


async def _approve(env, ticket, actor, approved=True):
    return await env.kernel.decide(
        source=ApprovalSource.TOOL, source_id=ticket.source_id,
        tenant_id=ticket.tenant_id, token=ticket.token,
        actor_id=actor, approved=approved,
    )


async def _consume(env, ticket, actor="requester-1"):
    return await env.kernel.consume(
        source=ApprovalSource.TOOL, source_id=ticket.source_id,
        tenant_id=ticket.tenant_id, token=ticket.token, actor_id=actor,
    )


def _ticket_doc(env, ticket) -> dict:
    for row in env.tickets.docs.values():
        if row.get("ticket_id") == ticket.ticket_id:
            return row
    raise AssertionError("ticket doc not found")


# ── R-3：consume 恰好一次 + 身份 + fail-closed ──────────────────────
@pytest.mark.asyncio
async def test_consume_approved_once(env):
    ticket = await _issue(env)
    await _approve(env, ticket, "approver-1")

    outcome = await _consume(env, ticket)
    assert outcome.ok is True
    assert outcome.state is ApprovalState.CONSUMED
    assert outcome.ticket_id == ticket.ticket_id
    doc = _ticket_doc(env, ticket)
    assert doc["state"] == "consumed"
    assert doc.get("consumed_by") == "requester-1"

    # 恰好一次：第二次消费必须被拒（SC-2 的状态证明即来源于此）
    with pytest.raises(ApprovalConflictError):
        await _consume(env, ticket)

    tools = [e["tool"] for e in env.events.docs.values()]
    assert "approval.tool.consumed" in tools


@pytest.mark.asyncio
async def test_consume_pending_is_conflict_not_notfound(env):
    # 双路由只对 NotFound 兜底；票据已存在但未批准必须 fail-closed（Conflict）
    ticket = await _issue(env)
    with pytest.raises(ApprovalConflictError):
        await _consume(env, ticket)


@pytest.mark.asyncio
async def test_consume_unknown_token_is_notfound(env):
    # 双路由只对 NotFound 兜底：本集合查无此 token（legacy 票据/未知票据）
    await _issue(env)
    with pytest.raises(ApprovalNotFoundError):
        await env.kernel.consume(
            source=ApprovalSource.TOOL, source_id="act-1", tenant_id="t-1",
            token="not-a-real-token", actor_id="requester-1",
        )


@pytest.mark.asyncio
async def test_consume_actor_mismatch_denied(env):
    # 消费是请求人的 resume 动作：actor 必须是签发时的申请人（与 legacy 同构）
    ticket = await _issue(env)
    await _approve(env, ticket, "approver-1")
    with pytest.raises(ApprovalActorMismatchError):
        await _consume(env, ticket, actor="someone-else")
    # 未消费成功，票据仍可被正确请求人消费
    outcome = await _consume(env, ticket)
    assert outcome.state is ApprovalState.CONSUMED


@pytest.mark.asyncio
async def test_consume_after_deadline_fail_closed(env):
    ticket = await _issue(env, deadline=_future(minutes=5))
    await _approve(env, ticket, "approver-1")
    env.kernel._clock = lambda: FIXED_NOW + timedelta(minutes=10)  # noqa: SLF001
    with pytest.raises(ApprovalConflictError):
        await _consume(env, ticket)
    assert _ticket_doc(env, ticket)["state"] == "expired"


@pytest.mark.asyncio
async def test_consumed_state_view_and_no_redecide(env):
    ticket = await _issue(env)
    await _approve(env, ticket, "approver-1")
    await _consume(env, ticket)

    with pytest.raises(ApprovalNotFoundError):
        await _approve(env, ticket, "approver-1")

    pending = await env.kernel.list_todos(tenant_id="t-1", approver_id="", status="pending")
    assert all(t.ticket_id != ticket.ticket_id for t in pending)
    todos = await env.kernel.list_todos(tenant_id="t-1", approver_id="", status="all")
    assert any(t.ticket_id == ticket.ticket_id and t.state == "consumed" for t in todos)


# ── SC-4：required_approvals 会签（FR-9 承接） ──────────────────────
@pytest.mark.asyncio
async def test_co_sign_two_distinct_approvers(env):
    ticket = await _issue(env, approver="", required_approvals=2)
    first = await _approve(env, ticket, "approver-a")
    assert first.ok is True
    assert first.state is ApprovalState.PENDING  # 未达数，仍待签
    doc = _ticket_doc(env, ticket)
    assert [a["decided_by"] for a in doc["approvals"]] == ["approver-a"]
    assert doc["state"] == "pending"

    second = await _approve(env, ticket, "approver-b")
    assert second.state is ApprovalState.APPROVED
    doc = _ticket_doc(env, ticket)
    assert len(doc["approvals"]) == 2
    assert doc["state"] == "approved"

    outcome = await _consume(env, ticket)
    assert outcome.state is ApprovalState.CONSUMED


@pytest.mark.asyncio
async def test_co_sign_duplicate_voter_rejected(env):
    ticket = await _issue(env, approver="", required_approvals=2)
    await _approve(env, ticket, "approver-a")
    with pytest.raises(ApprovalConflictError):
        await _approve(env, ticket, "approver-a")
    assert _ticket_doc(env, ticket)["state"] == "pending"


@pytest.mark.asyncio
async def test_co_sign_single_deny_closes_ticket(env):
    ticket = await _issue(env, approver="", required_approvals=2)
    await _approve(env, ticket, "approver-a")
    denied = await _approve(env, ticket, "approver-b", approved=False)
    assert denied.state is ApprovalState.DENIED
    with pytest.raises(ApprovalConflictError):
        await _consume(env, ticket)


@pytest.mark.asyncio
async def test_issue_required_approvals_default_one(env):
    ticket = await _issue(env)
    doc = _ticket_doc(env, ticket)
    assert int(doc.get("required_approvals") or 1) == 1
    assert doc.get("approvals") == []


# ── 空 approver 语义（落地口径补充） ────────────────────────────────
@pytest.mark.asyncio
async def test_empty_approver_skips_r5_but_blocks_self_approval(env):
    ticket = await _issue(env, approver="")
    # 申请人自批必须被拒（A2 拦截的内核侧对位）
    with pytest.raises(ApprovalActorMismatchError):
        await _approve(env, ticket, "requester-1")
    # 任意非申请人可决策（RBAC 由 /decide 端把关）
    outcome = await _approve(env, ticket, "any-admin")
    assert outcome.state is ApprovalState.APPROVED


@pytest.mark.asyncio
async def test_nonempty_approver_keeps_strict_r5(env):
    ticket = await _issue(env, approver="approver-1")
    with pytest.raises(ApprovalActorMismatchError):
        await _approve(env, ticket, "approver-2")
    # 既有严格路径不回归
    outcome = await _approve(env, ticket, "approver-1")
    assert outcome.state is ApprovalState.APPROVED
