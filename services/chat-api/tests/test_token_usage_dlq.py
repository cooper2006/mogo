"""058 T010/T011/T013 — 用量日志 DLQ 与对账的单测。

``services/chat-api/app/token_usage/dispatcher.py`` 内联实现了：

* ``_try_dlq_append``：写出死信 + 计数；
* ``submit``：队列满时改走 ``_try_dlq_append``；
* ``_run``：持久化异常时改走 ``_try_dlq_append``（不 ``task_done``）；
* ``_reconcile_token_usage``：从 DLQ 重放 ``token_usage_logs`` 并标记 ``processed``。

用内存假 DB 验证上述四条分支（T013 的「reconcile success / failed」含在内）。
"""

from __future__ import annotations

import asyncio

import pytest

from app.token_usage import dispatcher
from app.token_usage.dispatcher import TokenUsageDispatcher, _reconcile_token_usage
from app.token_usage.models import TokenUsageRecord


class _FakeCollection:
    def __init__(self) -> None:
        self.docs: list[dict] = []
        self._last_filter: dict | None = None
        self.update_calls: list[tuple] = []

    async def insert_one(self, doc) -> None:
        self.docs.append(doc)

    def find(self, filter_=None, *a, **k):
        self._last_filter = filter_
        return self

    async def to_list(self, length=None):
        if self._last_filter and "processed" in self._last_filter:
            return [d for d in self.docs if d.get("processed") == self._last_filter["processed"]]
        return list(self.docs)

    async def find_one(self, filter_=None, *a, **k):
        for d in self.docs:
            if all(self._matches(d, key, cond) for key, cond in (filter_ or {}).items()):
                return dict(d)
        return None

    async def create_index(self, *a, **k):
        return "organization_tenant_id_unique"

    @staticmethod
    def _matches(doc: dict, key: str, cond) -> bool:
        if not isinstance(cond, dict):
            return doc.get(key) == cond
        for op, value in cond.items():
            if op == "$lte" and not (int(doc.get(key) or 0) <= value):
                return False
            if op == "$gte" and not (int(doc.get(key) or 0) >= value):
                return False
            if op == "$ne" and doc.get(key) == value:
                return False
        return True

    async def update_one(self, filter_, update, **kwargs):
        self.update_calls.append((dict(filter_ or {}), update, kwargs))
        target = None
        for d in self.docs:
            if all(self._matches(d, key, cond) for key, cond in (filter_ or {}).items()):
                target = d
                break
        if target is None and kwargs.get("upsert"):
            doc = dict(filter_ or {})
            doc.update(update.get("$setOnInsert") or {})
            self.docs.append(doc)
            return _UpdateResult(0, upserted_id=doc.get("_id") or len(self.docs))
        if target is None:
            return _UpdateResult(0)
        for key, value in (update.get("$set") or {}).items():
            target[key] = value
        for key, value in (update.get("$inc") or {}).items():
            target[key] = int(target.get(key) or 0) + int(value)
        return _UpdateResult(1)


class _UpdateResult:
    def __init__(self, matched_count: int = 0, upserted_id=None) -> None:
        self.matched_count = matched_count
        self.upserted_id = upserted_id


class _FakeDB:
    def __init__(self) -> None:
        self.token_usage_dlq = _FakeCollection()
        self.token_usage_logs = _FakeCollection()
        self.organizations = _FakeCollection()
        self.organizations.docs.append(
            {
                "tenant_id": "t1",
                "tier": "free",
                "is_own_model": False,
                "used_points": 0,
                "total_points": 1000,
                "points_unlimited": False,
            }
        )

    def __getitem__(self, name: str):
        return getattr(self, name)

    def __getattr__(self, name: str):
        return _FakeCollection()


@pytest.fixture
def fake_db(monkeypatch):
    db = _FakeDB()
    monkeypatch.setattr(dispatcher, "get_db", lambda: db)
    import app.core.db as core_db

    monkeypatch.setattr(core_db, "get_db", lambda: db)
    import app.core.billing as core_billing

    monkeypatch.setattr(core_billing, "get_db", lambda: db)
    return db


def _make_record(request_id: str = "r1") -> TokenUsageRecord:
    return TokenUsageRecord(
        request_id=request_id,
        tenant_id="t1",
        user_id="u1",
        session_id="s1",
        trace_id="tr1",
        stage="chat",
        model_name="gpt-5.2",
        total_tokens=100,
    )


@pytest.mark.asyncio
async def test_try_dlq_append_writes_doc(fake_db) -> None:
    d = TokenUsageDispatcher()
    await d._try_dlq_append(_make_record(), "queue_full")
    assert len(fake_db.token_usage_dlq.docs) == 1
    doc = fake_db.token_usage_dlq.docs[0]
    assert doc["reason"] == "queue_full"
    assert doc["request_id"] == "r1"
    assert doc["processed"] is False


@pytest.mark.asyncio
async def test_submit_queue_full_triggers_dlq(fake_db) -> None:
    d = TokenUsageDispatcher()
    await d.start()
    # 确定性触发队列满分支：让 put_nowait 直接抛 QueueFull，
    # 不走「填满队列」路径（worker 并发消费会带来竞态）。
    d._queue.put_nowait = lambda r: (_ for _ in ()).throw(asyncio.QueueFull)
    ok = await d.submit(_make_record("r-overflow"))
    await d.stop()
    assert ok is False
    assert any(x["request_id"] == "r-overflow" for x in fake_db.token_usage_dlq.docs)


@pytest.mark.asyncio
async def test_reconcile_success_moves_dlq_to_logs(fake_db) -> None:
    fake_db.token_usage_dlq.docs.append(
        {
            "request_id": "r-dlq",
            "tenant_id": "t1",
            "user_id": "u1",
            "session_id": "s1",
            "trace_id": "tr1",
            "stage": "chat",
            "model_name": "gpt-5.2",
            "total_tokens": 50,
            "processed": False,
        }
    )
    await _reconcile_token_usage()
    # logs 增加
    assert len(fake_db.token_usage_logs.docs) == 1
    # dlq 标记为 processed
    assert fake_db.token_usage_dlq.docs[0]["processed"] is True


@pytest.mark.asyncio
async def test_reconcile_failure_retains_dlq(fake_db) -> None:
    fake_db.token_usage_dlq.docs.append(
        {
            "request_id": "r-dlq2",
            "tenant_id": "t1",
            "user_id": "u1",
            "session_id": "s1",
            "trace_id": "tr1",
            "stage": "chat",
            "model_name": "gpt-5.2",
            "total_tokens": 50,
            "processed": False,
        }
    )

    async def _boom_update(filter_, update, **kwargs):
        raise RuntimeError("db down")

    fake_db.token_usage_logs.update_one = _boom_update
    await _reconcile_token_usage()
    # 重放失败 → DLQ 保留（不标记 processed）
    assert fake_db.token_usage_dlq.docs[0]["processed"] is False


@pytest.mark.asyncio
async def test_worker_persists_record_without_name_error(fake_db) -> None:
    """The worker's happy path must reach token_usage_logs, not the DLQ.

    Regression: _run() referenced TokenUsageRepository, which was imported
    only inside the reconcile helpers. Every submitted usage record therefore
    raised NameError in the worker and was diverted to the DLQ, leaving
    token_usage_logs empty and the Admin Dashboard metrics all zero.
    """
    assert "TokenUsageRepository" in vars(dispatcher), (
        "TokenUsageRepository must be importable at module scope for _run()"
    )
    d = TokenUsageDispatcher()
    await d.start()
    try:
        ok = await d.submit(_make_record("r-worker"))
        assert ok is True
        await asyncio.wait_for(d._queue.join(), timeout=2)
    finally:
        await d.stop()

    assert len(fake_db.token_usage_logs.docs) == 1, (
        "worker failed to persist; DLQ=%r" % (fake_db.token_usage_dlq.docs,)
    )
    assert fake_db.token_usage_logs.docs[0]["request_id"] == "r-worker"
    assert fake_db.token_usage_dlq.docs == []


@pytest.mark.asyncio
async def test_try_dlq_append_keeps_reservation(fake_db) -> None:
    """队列满转 DLQ 时必须保留预扣值，重放才能正确差额结算。"""
    record = _make_record("r-reserved")
    record.request_payload["quota_reserved_tokens"] = 80
    await TokenUsageDispatcher()._try_dlq_append(record, "queue_full")
    assert fake_db.token_usage_dlq.docs[0]["quota_reserved_tokens"] == 80


@pytest.mark.asyncio
async def test_settle_billing_only_once(fake_db) -> None:
    """同一 request_id 的重复回调不得重复扣点。"""
    record = _make_record("r-settle")
    record.total_tokens = 50
    record.request_payload["quota_reserved_tokens"] = 80
    await TokenUsageDispatcher._settle_billing(record, first_insert=True)
    inc_calls = [c for c in fake_db.organizations.update_calls if "$inc" in c[1]]
    assert len(inc_calls) == 1
    assert inc_calls[0][1]["$inc"] == {"used_points": -30, "reserved_points": -80}
    await TokenUsageDispatcher._settle_billing(record, first_insert=False)
    assert len([c for c in fake_db.organizations.update_calls if "$inc" in c[1]]) == 1


@pytest.mark.asyncio
async def test_reconcile_is_idempotent_by_request_id(fake_db) -> None:
    """日志已落库时重放只跳过计费，不产生第二条文档。"""
    fake_db.token_usage_logs.docs.append(
        {"request_id": "r-dup", "tenant_id": "t1", "total_tokens": 50}
    )
    fake_db.token_usage_logs.update_calls.clear()
    fake_db.token_usage_dlq.docs.append(
        {
            "request_id": "r-dup",
            "tenant_id": "t1",
            "total_tokens": 50,
            "processed": False,
        }
    )
    await _reconcile_token_usage()
    assert len(fake_db.token_usage_logs.docs) == 1
    assert fake_db.token_usage_logs.update_calls[0][2].get("upsert") is True
    assert not any("$inc" in c[1] for c in fake_db.organizations.update_calls)


@pytest.mark.asyncio
async def test_reconcile_replays_reservation_settlement(fake_db) -> None:
    """DLQ 重放首次落库时必须补做差额结算（修复免费重放）。"""
    fake_db.token_usage_dlq.docs.append(
        {
            "request_id": "r-replay",
            "tenant_id": "t1",
            "total_tokens": 50,
            "quota_reserved_tokens": 80,
            "processed": False,
        }
    )
    await _reconcile_token_usage()
    assert len(fake_db.token_usage_logs.docs) == 1
    assert fake_db.token_usage_dlq.docs[0]["processed"] is True
    inc_calls = [c for c in fake_db.organizations.update_calls if "$inc" in c[1]]
    assert len(inc_calls) == 1
    assert inc_calls[0][1]["$inc"] == {"used_points": -30, "reserved_points": -80}

@pytest.mark.asyncio
async def test_dlq_append_keeps_full_record_snapshot(fake_db) -> None:
    """DLQ 必须保存完整 TokenUsageRecord 快照（session/明细字段不丢失）。"""
    record = TokenUsageRecord(
        request_id="r-full",
        tenant_id="t1",
        user_id="u1",
        session_id="s-full",
        trace_id="tr-full",
        stage="chat",
        model_name="gpt-5.2",
        prompt_tokens=11,
        completion_tokens=22,
        total_tokens=33,
        request_payload={"quota_reserved_tokens": 40, "messages": [{"role": "user"}]},
    )
    d = TokenUsageDispatcher()
    await d._try_dlq_append(record, "queue_full")
    doc = fake_db.token_usage_dlq.docs[0]
    assert doc["session_id"] == "s-full"
    assert doc["prompt_tokens"] == 11
    assert doc["completion_tokens"] == 22
    assert doc["request_payload"]["messages"] == [{"role": "user"}]
    assert doc["billing_status"] == "pending"


@pytest.mark.asyncio
async def test_run_settlement_failure_goes_to_dlq(fake_db, monkeypatch) -> None:
    """结算异常：日志已落库但账未结时写 DLQ 等对账，不因漏账永久丢失。"""
    async def failing_settle(*args, **kwargs):
        raise RuntimeError("settlement boom")

    monkeypatch.setattr(dispatcher.TokenUsageDispatcher, "_settle_billing", staticmethod(failing_settle))

    class _NoPush:
        async def push(self, record):
            from app.token_usage.models import TokenUsagePushResult

            return TokenUsagePushResult(enabled=False, pushed=False)

    d = TokenUsageDispatcher()
    d._push_service = _NoPush()
    d._queue = asyncio.Queue()
    d._queue.put_nowait(_make_record("r-pay"))
    d._running = True
    task = asyncio.create_task(d._run())
    await asyncio.sleep(0.05)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

    assert len(fake_db.token_usage_logs.docs) == 1
    assert len(fake_db.token_usage_dlq.docs) == 1
    assert fake_db.token_usage_dlq.docs[0]["request_id"] == "r-pay"
    assert fake_db.token_usage_dlq.docs[0]["billing_status"] == "pending"
    assert fake_db.token_usage_dlq.docs[0]["reason"].startswith("billing_error")


@pytest.mark.asyncio
async def test_reconcile_settles_pending_billing_once(fake_db) -> None:
    """billing_status=pending 的记录重放时补结算一次，并置 settled。"""
    fake_db.token_usage_dlq.docs.append(
        {
            "request_id": "r-pending",
            "tenant_id": "t1",
            "total_tokens": 50,
            "quota_reserved_tokens": 80,
            "processed": False,
            "billing_status": "pending",
        }
    )
    await _reconcile_token_usage()
    assert len(fake_db.token_usage_logs.docs) == 1
    assert fake_db.token_usage_dlq.docs[0]["processed"] is True
    assert fake_db.token_usage_dlq.docs[0]["billing_status"] == "settled"
    inc_calls = [c for c in fake_db.organizations.update_calls if "$inc" in c[1]]
    assert len(inc_calls) == 1
    assert inc_calls[0][1]["$inc"] == {"used_points": -30, "reserved_points": -80}

@pytest.mark.asyncio
async def test_reconcile_does_not_resettle_after_settled_push_failure(fake_db) -> None:
    """结算成功后 push 失败转 DLQ：对账重放不得再次扣点（billing_settled 认领）。"""
    record = _make_record("r-settled-push-failed")
    record.total_tokens = 50
    record.request_payload["quota_reserved_tokens"] = 80
    fake_db.token_usage_logs.docs.append(record.model_dump())
    assert await TokenUsageDispatcher._settle_billing_once(record) is True
    assert len([c for c in fake_db.organizations.update_calls if "$inc" in c[1]]) == 1

    fake_db.token_usage_dlq.docs.append(
        {
            "request_id": record.request_id,
            "tenant_id": "t1",
            "total_tokens": 50,
            "quota_reserved_tokens": 80,
            "processed": False,
            "billing_status": "pending",
        }
    )
    await _reconcile_token_usage()
    inc_calls = [c for c in fake_db.organizations.update_calls if "$inc" in c[1]]
    assert len(inc_calls) == 1
    assert fake_db.token_usage_dlq.docs[0]["processed"] is True


@pytest.mark.asyncio
async def test_reconcile_retry_after_processed_mark_failure_does_not_double_charge(fake_db) -> None:
    """对账结算成功但 DLQ processed 标记失败时，下一轮重放不得二次扣点。"""
    fake_db.token_usage_dlq.docs.append(
        {
            "request_id": "r-reconcile-mark-fail",
            "tenant_id": "t1",
            "total_tokens": 50,
            "quota_reserved_tokens": 80,
            "processed": False,
            "billing_status": "pending",
        }
    )
    real_update = fake_db.token_usage_dlq.update_one
    state = {"calls": 0}

    async def flaky_update(filter_, update, **kwargs):
        state["calls"] += 1
        if state["calls"] == 1:
            raise RuntimeError("dlq write failed")
        return await real_update(filter_, update, **kwargs)

    fake_db.token_usage_dlq.update_one = flaky_update
    await _reconcile_token_usage()
    assert fake_db.token_usage_dlq.docs[0]["processed"] is False

    await _reconcile_token_usage()
    inc_calls = [c for c in fake_db.organizations.update_calls if "$inc" in c[1]]
    assert len(inc_calls) == 1
    assert fake_db.token_usage_dlq.docs[0]["processed"] is True


@pytest.mark.asyncio
async def test_settle_billing_claim_released_when_settlement_fails(fake_db, monkeypatch) -> None:
    """结算抛错时回滚 billing_settled 认领，对账才能补结算一次。"""
    record = _make_record("r-claim-released")
    record.total_tokens = 50
    fake_db.token_usage_logs.docs.append(record.model_dump())

    original = TokenUsageDispatcher._settle_billing
    state = {"calls": 0}

    async def boom_once(rec, *, first_insert):
        state["calls"] += 1
        if state["calls"] == 1:
            raise RuntimeError("settlement boom")
        return await original(rec, first_insert=first_insert)

    monkeypatch.setattr(TokenUsageDispatcher, "_settle_billing", staticmethod(boom_once))
    with pytest.raises(RuntimeError):
        await TokenUsageDispatcher._settle_billing_once(record)
    assert fake_db.token_usage_logs.docs[0]["billing_settled"] is False

    assert await TokenUsageDispatcher._settle_billing_once(record) is True
    assert fake_db.token_usage_logs.docs[0]["billing_settled"] is True
    inc_calls = [c for c in fake_db.organizations.update_calls if "$inc" in c[1]]
    assert len(inc_calls) == 1
