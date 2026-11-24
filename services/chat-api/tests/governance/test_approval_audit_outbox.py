"""060 G5 / D4（OQ4=B）—— 审批审计 outbox 行为测试。

spec 060 US5：审计 sink 写失败不再丢弃事件，而是落入业务库
``approval_audit_outbox``，由后台重试回放，并提供失败计数指标；
不新增数据库拓扑。本文件定义并锁定该行为（test-first）。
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
_spec = importlib.util.spec_from_file_location("approval_kernel_outbox_under_test", _KERNEL_PATH)
ak = importlib.util.module_from_spec(_spec)
sys.modules["approval_kernel_outbox_under_test"] = ak
_spec.loader.exec_module(ak)

ApprovalKernel = ak.ApprovalKernel
ApprovalSource = ak.ApprovalSource

FIXED_NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=timezone.utc)


class _Result:
    def __init__(self, modified_count: int = 0, deleted_count: int = 0, inserted_id: str = "") -> None:
        self.modified_count = modified_count
        self.deleted_count = deleted_count
        self.inserted_id = inserted_id


class _Cursor:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    def sort(self, key: str, direction: int = 1) -> "_Cursor":
        self._rows.sort(key=lambda r: r.get(key), reverse=direction == -1)
        return self

    def limit(self, length: int) -> "_Cursor":
        self._rows = self._rows[:length]
        return self

    async def to_list(self, length: int | None = None) -> list[dict]:
        rows = [dict(r) for r in self._rows]
        return rows[:length] if length else rows


def _matches(doc: dict, query: dict) -> bool:
    for key, cond in query.items():
        value = doc.get(key)
        if isinstance(cond, dict):
            if "$lt" in cond and not (value is not None and value < cond["$lt"]):
                return False
            if "$lte" in cond and not (value is not None and value <= cond["$lte"]):
                return False
            if "$ne" in cond and value == cond["$ne"]:
                return False
            if not any(op.startswith("$") for op in cond) and value != cond:
                return False
        elif value != cond:
            return False
    return True


class FakeCollection:
    """支持内核与 outbox 所用最小 Mongo 子集。"""

    def __init__(self) -> None:
        self.docs: dict[str, dict] = {}
        self.fail_inserts = False

    async def insert_one(self, doc: dict) -> _Result:
        if self.fail_inserts:
            raise RuntimeError("simulated audit storage outage")
        row = dict(doc)
        row.setdefault("_id", uuid.uuid4().hex)
        self.docs[row["_id"]] = row
        return _Result(inserted_id=row["_id"])

    async def find_one(self, query: dict) -> dict | None:
        for row in self.docs.values():
            if _matches(row, query):
                return dict(row)
        return None

    def find(self, query: dict, *args, **kwargs) -> _Cursor:
        return _Cursor([r for r in self.docs.values() if _matches(r, query)])

    async def update_one(self, flt: dict, update: dict) -> _Result:
        for _id, row in self.docs.items():
            if not _matches(row, flt):
                continue
            for k, v in (update.get("$set") or {}).items():
                row[k] = v
            for k, v in (update.get("$inc") or {}).items():
                row[k] = int(row.get(k) or 0) + v
            return _Result(modified_count=1)
        return _Result(modified_count=0)

    async def delete_one(self, flt: dict) -> _Result:
        for _id, row in list(self.docs.items()):
            if _matches(row, flt):
                del self.docs[_id]
                return _Result(deleted_count=1)
        return _Result(deleted_count=0)


class FakeDB:
    def __init__(self) -> None:
        self._colls: dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        return self._colls.setdefault(name, FakeCollection())


@pytest.fixture
def env():
    db = FakeDB()
    kernel = ApprovalKernel(db=db, audit_db=db, clock=lambda: FIXED_NOW)
    return types.SimpleNamespace(
        db=db,
        kernel=kernel,
        events=db[ak.GATE_EVENTS_COLLECTION],
        outbox=db[ak.AUDIT_OUTBOX_COLLECTION],
        tickets=db[ak.TICKETS_COLLECTION],
    )


async def _issue(env):
    return await env.kernel.issue(
        source=ApprovalSource.TOOL, source_id="act-1", tenant_id="t-1",
        actor_id="requester-1", approver_id="approver-1",
        deadline=FIXED_NOW + timedelta(minutes=5),
    )


@pytest.mark.asyncio
async def test_outbox_collection_constant_defined(env):
    assert ak.AUDIT_OUTBOX_COLLECTION == "approval_audit_outbox"


@pytest.mark.asyncio
async def test_audit_failure_parks_event_in_outbox(env):
    """审计 sink 连续失败后，事件必须落 outbox 一行，而不是被丢弃。"""
    env.events.fail_inserts = True
    before = ak.audit_parked_count()
    ticket = await _issue(env)  # 业务不因审计失败而中断
    assert ticket.ticket_id
    assert env.events.docs == {}
    rows = await env.outbox.find({}).to_list()
    assert len(rows) == 1
    parked = rows[0]["event"]
    assert parked["tool"] == "approval.tool.issued"
    assert parked["tenant_id"] == "t-1"
    assert parked["layer"] == "approval_kernel"
    assert rows[0]["tenant_id"] == "t-1"  # 租户 purge 依赖顶层键
    assert rows[0]["attempts"] == 0
    assert ak.audit_parked_count() == before + 1


@pytest.mark.asyncio
async def test_flush_replays_parked_event_into_audit(env):
    env.events.fail_inserts = True
    await _issue(env)
    parked_id = (await env.outbox.find({}).to_list())[0]["event"]["event_id"]

    env.events.fail_inserts = False
    replayed = await env.kernel.flush_audit_outbox()
    assert replayed == 1
    events = await env.events.find({}).to_list()
    assert [e["event_id"] for e in events] == [parked_id]
    assert (await env.outbox.find({}).to_list()) == []


@pytest.mark.asyncio
async def test_flush_counts_attempts_when_audit_still_failing(env):
    env.events.fail_inserts = True
    await _issue(env)
    replayed = await env.kernel.flush_audit_outbox()
    assert replayed == 0
    rows = await env.outbox.find({}).to_list()
    assert len(rows) == 1 and rows[0]["attempts"] == 1


@pytest.mark.asyncio
async def test_dead_letter_after_max_attempts(env):
    env.events.fail_inserts = True
    await _issue(env)
    for _ in range(ak.OUTBOX_MAX_ATTEMPTS):
        await env.kernel.flush_audit_outbox()
    rows = await env.outbox.find({}).to_list()
    assert len(rows) == 1
    assert rows[0].get("status") == "dead"
    # dead 行不再被重试扫描捞出
    assert await env.kernel.flush_audit_outbox() == 0


@pytest.mark.asyncio
async def test_park_failure_does_not_raise(env):
    """业务库也不可用时，park 失败只记日志，绝不向上抛（不阻断业务）。"""
    env.events.fail_inserts = True
    env.outbox.fail_inserts = True
    ticket = await _issue(env)
    assert ticket.ticket_id


# ---------------------------------------------------------------------------
# DS-3 (2026-11-24): audit DB separation without touching any kernel copy
# ---------------------------------------------------------------------------


async def _issue_on(kernel):
    return await kernel.issue(
        source=ApprovalSource.TOOL, source_id="act-audit-db", tenant_id="t-1",
        actor_id="requester-1", approver_id="approver-1",
        deadline=FIXED_NOW + timedelta(minutes=5),
    )


@pytest.mark.asyncio
async def test_events_target_audit_db_with_zero_business_writes(monkeypatch):
    """配了审计库后，kernel._events() 惰性 try-import 命中 get_audit_db：
    直接审计写入只落审计库，业务库 gate_events 零新增。五份 kernel 副本不改。
    """
    import app.core.db as core_db

    business_db, audit_db = FakeDB(), FakeDB()
    monkeypatch.setattr(core_db, "get_db", lambda: business_db)
    monkeypatch.setattr(core_db, "get_audit_db", lambda: audit_db)
    kernel = ApprovalKernel(clock=lambda: FIXED_NOW)

    assert kernel._events() is audit_db[ak.GATE_EVENTS_COLLECTION]
    ticket = await _issue_on(kernel)
    assert ticket.ticket_id
    assert len(audit_db[ak.GATE_EVENTS_COLLECTION].docs) == 1
    assert audit_db[ak.GATE_EVENTS_COLLECTION].docs != {}
    assert business_db[ak.GATE_EVENTS_COLLECTION].docs == {}, "业务库零新增"
    assert business_db[ak.AUDIT_OUTBOX_COLLECTION].docs == {}


@pytest.mark.asyncio
async def test_park_then_flush_writes_audit_db(monkeypatch):
    """park 仍在业务库 outbox（租户键扫描需要），flush 回放必须写审计库。"""
    import app.core.db as core_db

    business_db, audit_db = FakeDB(), FakeDB()
    audit_db[ak.GATE_EVENTS_COLLECTION].fail_inserts = True
    monkeypatch.setattr(core_db, "get_db", lambda: business_db)
    monkeypatch.setattr(core_db, "get_audit_db", lambda: audit_db)
    kernel = ApprovalKernel(clock=lambda: FIXED_NOW)

    await _issue_on(kernel)
    parked = await business_db[ak.AUDIT_OUTBOX_COLLECTION].find({}).to_list()
    assert len(parked) == 1, "park 落在业务库 outbox"
    assert audit_db[ak.GATE_EVENTS_COLLECTION].docs == {}

    audit_db[ak.GATE_EVENTS_COLLECTION].fail_inserts = False
    assert await kernel.flush_audit_outbox() == 1
    assert len(audit_db[ak.GATE_EVENTS_COLLECTION].docs) == 1
    assert business_db[ak.GATE_EVENTS_COLLECTION].docs == {}
    assert await business_db[ak.AUDIT_OUTBOX_COLLECTION].find({}).to_list() == []


def test_get_audit_db_falls_back_to_business_db_without_config(monkeypatch):
    """无 MONGODB_AUDIT_DB → get_audit_db() 解析到 MONGODB_DB（业务库），
    与未配置审计库的历史部署完全兼容。
    """
    import app.core.db as core_db

    class _FakeClient:
        def __init__(self) -> None:
            self.names: list[str] = []

        def __getitem__(self, name: str):
            self.names.append(name)
            return object()

        def close(self) -> None:
            pass

    client = _FakeClient()

    def fake_init_db() -> None:
        core_db._client = client

    monkeypatch.setattr(core_db, "init_db", fake_init_db)
    monkeypatch.setattr(core_db, "is_panweidb_backend", lambda: False)
    monkeypatch.setattr(core_db, "_client", None)
    monkeypatch.setattr(core_db, "_audit_db", None)

    settings = core_db.get_settings()
    monkeypatch.setattr(settings, "MONGODB_DB", "biz-db")
    monkeypatch.setattr(settings, "MONGODB_AUDIT_DB", "")
    monkeypatch.setattr(core_db, "get_settings", lambda: settings)

    core_db.get_audit_db()
    assert client.names[-1] == "biz-db"


def test_get_audit_db_uses_configured_audit_database(monkeypatch):
    """配了 MONGODB_AUDIT_DB → get_audit_db() 指向独立库，不再回退业务库。"""
    import app.core.db as core_db

    class _FakeClient:
        def __init__(self) -> None:
            self.names: list[str] = []

        def __getitem__(self, name: str):
            self.names.append(name)
            return object()

        def close(self) -> None:
            pass

    client = _FakeClient()
    monkeypatch.setattr(core_db, "init_db", lambda: setattr(core_db, "_client", client))
    monkeypatch.setattr(core_db, "is_panweidb_backend", lambda: False)
    monkeypatch.setattr(core_db, "_client", None)
    monkeypatch.setattr(core_db, "_audit_db", None)

    settings = core_db.get_settings()
    monkeypatch.setattr(settings, "MONGODB_DB", "biz-db")
    monkeypatch.setattr(settings, "MONGODB_AUDIT_DB", "audit-db")
    monkeypatch.setattr(core_db, "get_settings", lambda: settings)

    core_db.get_audit_db()
    assert client.names[-1] == "audit-db"
