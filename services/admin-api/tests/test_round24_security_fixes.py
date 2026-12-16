from __future__ import annotations

import pytest
from datetime import datetime, timedelta, timezone
from pydantic import ValidationError

from app.api.routes.skills import (
    MAX_BATCH_INPUT_TYPES,
    MAX_BATCH_STEPS,
    ScriptPluginGeneratePayload,
    WorkflowLogicCheckPayload,
    WorkflowStepsGeneratePayload,
)
from app.cache import protection as protection_mod
from app.security import mfa_policy as mp


@pytest.mark.asyncio
async def test_mfa_failure_tracker_keys_are_bounded(monkeypatch):
    # Failure keys carry client_ip, so forged IPs must not grow the map.
    monkeypatch.setattr(mp, "MAX_TRACKED_FAILURE_KEYS", 5)
    tracker = mp.InMemoryFailureTracker()
    for i in range(12):
        await tracker.record_failure(f"key-{i}", now=1000.0 + i)
    assert len(tracker._states) <= 5
    assert "key-0" not in tracker._states
    assert "key-11" in tracker._states


@pytest.mark.asyncio
async def test_mfa_used_step_store_buckets_are_bounded(monkeypatch):
    # Expired entries and scope count both need hard caps.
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


def test_mutex_guard_local_locks_are_bounded(monkeypatch):
    # Singleflight keys can be high-cardinality; the lock map must be capped.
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


@pytest.mark.parametrize(
    "payload_cls,field,cap",
    [
        (WorkflowStepsGeneratePayload, "existingSteps", MAX_BATCH_STEPS),
        (WorkflowLogicCheckPayload, "steps", MAX_BATCH_STEPS),
        (ScriptPluginGeneratePayload, "selectedInputTypes", MAX_BATCH_INPUT_TYPES),
    ],
)
def test_admin_skill_batch_fields_are_bounded(payload_cls, field, cap):
    # Batch list fields must reject oversized request arrays.
    kwargs = {"name": "s"} if payload_cls is not ScriptPluginGeneratePayload else {"processingInstruction": "x"}
    kwargs[field] = ["x"] * (cap + 1)
    with pytest.raises(ValidationError):
        payload_cls(**kwargs)
