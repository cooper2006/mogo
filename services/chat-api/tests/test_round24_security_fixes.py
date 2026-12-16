from __future__ import annotations

import pytest
from datetime import datetime, timedelta, timezone
from pydantic import ValidationError

from app.api.endpoints.sessions import (
    MAX_SESSION_APPEND_MESSAGES,
    MAX_SESSION_CREATE_MESSAGES,
    MessageIn,
    MessageAppend,
    SessionCreate,
)
from app.api.endpoints.skills import (
    MAX_BATCH_TAGS,
    MAX_BATCH_WORKFLOW_ITEMS,
    SkillGenerateRequest,
    WorkflowLogicCheckRequest,
)
from app.cache import protection as protection_mod
from app.governance import action_receipt_store as ars_mod
from app.governance.action_receipt import ActionReceipt
from app.security import mfa_policy as mp
from app.services.session_versioning import co_presence as cp_mod


@pytest.mark.asyncio
async def test_mfa_failure_tracker_keys_are_bounded(monkeypatch):
    # 失败 key 含 client_ip，必须防止伪造 IP 撑爆内存。
    monkeypatch.setattr(mp, "MAX_TRACKED_FAILURE_KEYS", 5)
    tracker = mp.InMemoryFailureTracker()
    for i in range(12):
        await tracker.record_failure(f"key-{i}", now=1000.0 + i)
    assert len(tracker._states) <= 5
    assert "key-0" not in tracker._states
    assert "key-11" in tracker._states


@pytest.mark.asyncio
async def test_mfa_used_step_store_buckets_are_bounded(monkeypatch):
    # 过期条目与 scope 数量都必须有硬上限。
    monkeypatch.setattr(mp, "MAX_USED_STEP_SCOPES", 4)
    monkeypatch.setattr(mp, "MAX_USED_STEPS_PER_SCOPE", 3)
    store = mp.InMemoryUsedStepStore()
    expires = datetime.now(timezone.utc) + timedelta(seconds=90)
    for i in range(8):
        await store.mark_used(f"scope-{i}", [i, i + 1, i + 2, i + 3], expires_at=expires)
    assert len(store._entries) <= 4
    assert all(len(bucket) <= 3 for bucket in store._entries.values())
    assert "scope-0" not in store._entries
    assert "scope-7" in store._entries


@pytest.mark.asyncio
async def test_action_receipt_store_indexes_are_bounded(monkeypatch):
    # 三张内存索引必须同步淘汰，避免容量无界增长。
    monkeypatch.setattr(ars_mod, "MAX_CACHED_RECEIPTS", 4)
    store = ars_mod.ActionReceiptStore()
    for i in range(10):
        await store.upsert(ActionReceipt(
            action_id=f"a-{i}",
            idempotency_key=f"i-{i}",
            status="succeeded",
            business_key=f"b-{i}",
        ))
    assert len(store._by_action_id) <= 4
    assert len(store._by_idempotency) <= 4
    assert len(store._by_business) <= 4
    assert "a-0" not in store._by_action_id
    assert "a-9" in store._by_action_id


@pytest.mark.asyncio
async def test_co_presence_in_memory_sessions_are_bounded(monkeypatch):
    # TTL 只在查询时过滤，不删 key，因此需要写入侧硬上限。
    monkeypatch.setattr(cp_mod, "MAX_TRACKED_SESSIONS", 3)
    presence = cp_mod.CoPresence()
    for i in range(8):
        await presence.heartbeat(f"s-{i}", "u1", now=1000.0 + i)
        await presence.merge_messages(f"m-{i}", [i])
    assert len(presence._beats) <= 3
    assert len(presence._seq_state) <= 3


def test_mutex_guard_local_locks_are_bounded(monkeypatch):
    # singleflight key 可高基数，本地锁字典必须有硬上限。
    monkeypatch.setattr(protection_mod, "MAX_LOCAL_LOCKS", 4)

    class FakeManager:
        backend = "memory"
        namespace = "test"

    guard = protection_mod.MutexGuard(FakeManager())
    for i in range(10):
        assert guard.acquire(f"key-{i}") is True
        guard.release(f"key-{i}")
    assert len(guard._local_locks) <= 4
    assert guard.acquire("new-key") is True
    guard.release("new-key")


def test_session_message_batches_are_bounded():
    # 单次创建/追加消息必须有长度上限，避免全量载入内存并写库。
    message = {"role": "user", "content": "x"}
    with pytest.raises(ValidationError):
        SessionCreate(user_id="u", messages=[message] * (MAX_SESSION_CREATE_MESSAGES + 1))
    with pytest.raises(ValidationError):
        MessageAppend(user_id="u", messages=[message] * (MAX_SESSION_APPEND_MESSAGES + 1))
    assert SessionCreate(user_id="u", messages=[message]).messages == [MessageIn(**message)]


def test_skill_batch_fields_are_bounded():
    # 技能生成/检查的批量字段必须限制长度。
    with pytest.raises(ValidationError):
        SkillGenerateRequest(user_id="u", name="s", tags=["t"] * (MAX_BATCH_TAGS + 1))
    with pytest.raises(ValidationError):
        WorkflowLogicCheckRequest(name="s", steps=["x"] * (MAX_BATCH_WORKFLOW_ITEMS + 1))
    assert SkillGenerateRequest(user_id="u", name="s", tags=["t"]).tags == ["t"]
