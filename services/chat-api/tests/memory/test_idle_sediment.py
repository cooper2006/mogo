"""Tests for the idle-session sedimentation sweep (2026-11-30).

The sweep exists because nothing in the product emitted 002 ``SessionEnd``:
sessions stayed ``ended_at`` null forever and 017 sedimentation never ran.
These tests pin the three properties the loop relies on — which sessions it
picks, what it passes to ``end_session``, and that one bad session cannot
abort the rest of the run.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.memory import idle_sediment


class _Cursor:
    def __init__(self, docs: list[dict], collection: "_Collection") -> None:
        self._docs = docs
        self._collection = collection
        self._limit: int | None = None

    def sort(self, key, direction=None):  # noqa: ANN001 - mirror pymongo API
        self._collection.sort_key = key
        return self

    def limit(self, count: int) -> "_Cursor":
        self._limit = count
        return self

    async def to_list(self) -> list[dict]:
        docs = self._docs if self._limit is None else self._docs[: self._limit]
        return docs


class _Collection:
    def __init__(self, docs: list[dict]) -> None:
        self._docs = docs
        self.query: dict | None = None
        self.projection: dict | None = None
        self.sort_key = None

    def find(self, query: dict, projection: dict | None = None) -> _Cursor:
        self.query = query
        self.projection = projection
        return _Cursor(self._docs, self)


class _DB:
    def __init__(self, docs: list[dict]) -> None:
        self.chat_sessions = _Collection(docs)


class _FakePersistence:
    def __init__(self, fail_for: set[str] | None = None) -> None:
        self.calls: list[dict] = []
        self._fail_for = fail_for or set()

    async def end_session(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs["session_id"] in self._fail_for:
            raise RuntimeError("boom")
        return {"_id": kwargs["session_id"]}


def _doc(session_id: str, *, tenant: str = "t1", user: str = "u1") -> dict:
    return {"_id": session_id, "tenant_id": tenant, "user_id": user}


def _install(monkeypatch, docs: list[dict], persistence: _FakePersistence) -> _DB:
    db = _DB(docs)
    monkeypatch.setattr(idle_sediment, "get_db", lambda: db)
    import app.services.session_persistence_service as sps

    monkeypatch.setattr(sps, "session_persistence_service", persistence)
    return db


async def test_sweep_ends_every_candidate_with_idle_reason(monkeypatch) -> None:
    persistence = _FakePersistence()
    db = _install(monkeypatch, [_doc("s1"), _doc("s2", user="u2")], persistence)

    outcome = await idle_sediment.sweep_idle_sessions(idle_hours=24, max_per_run=5)

    assert outcome["candidates"] == 2
    assert outcome["ended"] == 2
    assert outcome["failed"] == 0
    assert [c["session_id"] for c in persistence.calls] == ["s1", "s2"]
    assert {c["reason"] for c in persistence.calls} == {"idle_timeout"}
    assert persistence.calls[1]["user_id"] == "u2"
    assert persistence.calls[0]["tenant_id"] == "t1"
    # Never end an already-ended or soft-deleted session.
    assert db.chat_sessions.query["ended_at"] is None
    assert db.chat_sessions.query["deleted_at"] is None
    assert isinstance(db.chat_sessions.query["updated_at"]["$lt"], datetime)


async def test_sweep_cutoff_matches_idle_hours(monkeypatch) -> None:
    persistence = _FakePersistence()
    db = _install(monkeypatch, [], persistence)
    now = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)

    outcome = await idle_sediment.sweep_idle_sessions(
        idle_hours=6, max_per_run=3, max_age_days=7, now=now
    )

    window = db.chat_sessions.query["updated_at"]
    assert window["$lt"] == now - timedelta(hours=6)
    # Only sessions touched in the last 7 days are candidates.
    assert window["$gte"] == now - timedelta(days=7)
    assert outcome["max_age_days"] == 7


async def test_zero_max_age_backfills_whole_history(monkeypatch) -> None:
    persistence = _FakePersistence()
    db = _install(monkeypatch, [], persistence)
    now = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)

    outcome = await idle_sediment.sweep_idle_sessions(
        idle_hours=24, max_per_run=3, max_age_days=0, now=now
    )

    assert "$gte" not in db.chat_sessions.query["updated_at"]
    assert outcome["max_age_days"] == 0
    assert outcome["floor"] is None


async def test_sweep_respects_max_per_run(monkeypatch) -> None:
    persistence = _FakePersistence()
    _install(monkeypatch, [_doc("s1"), _doc("s2"), _doc("s3")], persistence)

    outcome = await idle_sediment.sweep_idle_sessions(idle_hours=24, max_per_run=2)

    assert outcome["candidates"] == 2
    assert len(persistence.calls) == 2


async def test_one_failure_does_not_abort_the_sweep(monkeypatch) -> None:
    persistence = _FakePersistence(fail_for={"s1"})
    _install(monkeypatch, [_doc("s1"), _doc("s2")], persistence)

    outcome = await idle_sediment.sweep_idle_sessions(idle_hours=24, max_per_run=5)

    assert outcome["ended"] == 1
    assert outcome["failed"] == 1
    assert [c["session_id"] for c in persistence.calls] == ["s1", "s2"]


async def test_session_without_scope_is_skipped(monkeypatch) -> None:
    persistence = _FakePersistence()
    _install(monkeypatch, [{"_id": "s1", "tenant_id": "t1", "user_id": ""}], persistence)

    outcome = await idle_sediment.sweep_idle_sessions(idle_hours=24, max_per_run=5)

    assert outcome["ended"] == 0
    assert outcome["failed"] == 1
    assert persistence.calls == []
