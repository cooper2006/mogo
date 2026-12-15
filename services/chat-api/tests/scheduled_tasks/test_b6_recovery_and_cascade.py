"""B6 (2026-11-16 design review): scheduled-task recovery guarantees.

- ``delete_job`` cascades run rows so a deleted job cannot orphan runs.
- ``recover_stale_running_runs`` resets crashed ``running`` rows back to
  ``queued`` (clearing the lease) so the dispatcher can re-claim them.
"""

import asyncio
from datetime import timedelta

import pytest

from app.core.ids import to_backend_id
from app.core.tenant import resolve_tenant_id
from app.scheduled_tasks import repository as repo_module
from app.scheduled_tasks.repository import ScheduledTaskRepository
from app.scheduled_tasks.schedule import utc_now


class _FakeResult:
    def __init__(self, count: int) -> None:
        self.deleted_count = count
        self.modified_count = count


def _matches(doc: dict, flt: dict) -> bool:
    for key, value in flt.items():
        actual = doc.get(key)
        if isinstance(value, dict):
            for op, operand in value.items():
                if op == "$lt" and not (actual is not None and actual < operand):
                    return False
                elif op != "$lt":
                    raise AssertionError(f"unsupported operator in test fake: {op}")
        elif actual != value:
            return False
    return True


class _FakeCol:
    def __init__(self, docs: list[dict]) -> None:
        self.docs = docs

    async def delete_many(self, flt: dict) -> _FakeResult:
        before = len(self.docs)
        self.docs = [d for d in self.docs if not _matches(d, flt)]
        return _FakeResult(before - len(self.docs))

    async def delete_one(self, flt: dict) -> _FakeResult:
        for i, d in enumerate(self.docs):
            if _matches(d, flt):
                self.docs.pop(i)
                return _FakeResult(1)
        return _FakeResult(0)

    async def update_many(self, flt: dict, update: dict) -> _FakeResult:
        count = 0
        for d in self.docs:
            if _matches(d, flt):
                d.update(update.get("$set", {}))
                for key in update.get("$unset") or {}:
                    d.pop(key, None)
                count += 1
        return _FakeResult(count)


class _FakeDb:
    def __init__(self) -> None:
        self.cols: dict[str, _FakeCol] = {}

    def __getitem__(self, name: str) -> _FakeCol:
        return self.cols.setdefault(name, _FakeCol([]))


@pytest.fixture()
def db(monkeypatch) -> _FakeDb:
    fake = _FakeDb()
    monkeypatch.setattr(repo_module, "get_db", lambda: fake)
    return fake


def test_recover_stale_running_runs_resets_only_stale_rows(db) -> None:
    now = utc_now()
    stale = {
        "run_id": "r1",
        "status": "running",
        "started_at": now - timedelta(minutes=30),
        "updated_at": now - timedelta(minutes=30),
        "dispatch_owner": "worker-1",
        "dispatch_lease_until": now - timedelta(minutes=20),
    }
    fresh = {
        "run_id": "r2",
        "status": "running",
        "started_at": now - timedelta(minutes=30),
        "updated_at": now - timedelta(minutes=1),
    }
    done = {"run_id": "r3", "status": "completed", "started_at": now - timedelta(minutes=60)}
    db["scheduled_job_runs"].docs.extend([stale, fresh, done])

    recovered = asyncio.run(
        ScheduledTaskRepository().recover_stale_running_runs(stale_after_minutes=10)
    )

    assert recovered == 1
    assert stale["status"] == "queued"
    assert "dispatch_owner" not in stale, "lease fields must be cleared for re-claim"
    assert "dispatch_lease_until" not in stale
    assert fresh["status"] == "running", "a live run inside the window must not be reset"
    assert done["status"] == "completed"


def test_delete_job_cascades_run_rows_and_keeps_foreign(db) -> None:
    job_id = to_backend_id("a" * 32)
    tenant = resolve_tenant_id("t-1")
    db["scheduled_jobs"].docs.append({"_id": job_id, "tenant_id": tenant, "owner_user_id": "u-1"})
    db["scheduled_job_runs"].docs.extend(
        [
            {"run_id": "r1", "job_id": str(job_id), "tenant_id": tenant, "owner_user_id": "u-1"},
            {"run_id": "r2", "job_id": str(job_id), "tenant_id": tenant, "owner_user_id": "u-1"},
            {"run_id": "r3", "job_id": "other-job", "tenant_id": tenant, "owner_user_id": "u-1"},
            {"run_id": "r4", "job_id": str(job_id), "tenant_id": "other-tenant", "owner_user_id": "u-1"},
        ]
    )

    ok = asyncio.run(
        ScheduledTaskRepository().delete_job(str(job_id), tenant_id=tenant, user_id="u-1")
    )

    assert ok is True
    assert db["scheduled_jobs"].docs == []
    left = sorted(d["run_id"] for d in db["scheduled_job_runs"].docs)
    assert left == ["r3", "r4"], "only the deleted job's own-tenant runs must go"
