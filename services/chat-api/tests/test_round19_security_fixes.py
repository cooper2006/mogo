"""Round 19: bounded in-memory caches, background task references and fork caps."""

from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException

from app.api.endpoints import auth, sessions
from app.core import background_tasks
from app.scheduled_tasks.scheduler import ScheduledTaskScheduler
from app.services import ontology_permission


def test_auth_attempts_dict_has_hard_key_cap(monkeypatch) -> None:
    monkeypatch.setattr(auth, "_auth_attempts", {})
    cap = auth._AUTH_ATTEMPTS_MAX_KEYS
    for index in range(cap + 50):
        auth._auth_rate_limit_record(f"key-{index}", window=3600)
    assert len(auth._auth_attempts) == cap
    assert f"key-{cap + 49}" in auth._auth_attempts
    assert "key-0" not in auth._auth_attempts


def test_ontology_permission_cache_is_bounded(monkeypatch) -> None:
    monkeypatch.setattr(ontology_permission, "_cache", {})
    cap = ontology_permission.CACHE_MAX_ENTRIES
    for index in range(cap + 1):
        ontology_permission._cache_put((f"tenant-{index}", "user"), frozenset({"read"}))
    assert len(ontology_permission._cache) == cap
    assert ("tenant-0", "user") not in ontology_permission._cache


def test_dispatch_now_keeps_strong_reference_until_task_finishes(monkeypatch) -> None:
    scheduler = ScheduledTaskScheduler()
    gate = asyncio.Event()
    created = []

    async def create_run(job, *, scheduled_for, manual=False):
        created.append(manual)
        return {"run_id": "run-1"}

    async def claim_and_execute(job, run):
        await gate.wait()

    async def scenario() -> None:
        run = await scheduler.dispatch_now({"job_id": "job-1"})
        assert run == {"run_id": "run-1"}
        assert created == [True]
        assert len(scheduler._run_tasks) == 1
        gate.set()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert scheduler._run_tasks == set()

    monkeypatch.setattr(
        "app.scheduled_tasks.scheduler.scheduled_task_repository.create_run", create_run
    )
    monkeypatch.setattr(scheduler, "_claim_and_execute", claim_and_execute)
    asyncio.run(scenario())


class _Cursor:
    def __init__(self, docs: list[dict]) -> None:
        self._docs = docs

    def sort(self, *_args, **_kwargs):
        return self

    async def to_list(self, length: int | None = None):
        return list(self._docs if length is None else self._docs[:length])


class _Collection:
    def __init__(self, docs: list[dict]) -> None:
        self._docs = docs

    def find(self, *_args, **_kwargs) -> _Cursor:
        return _Cursor(self._docs)

    async def find_one(self, *_args, **_kwargs):
        return self._docs[0] if self._docs else None


class _Db:
    def __init__(self, source: dict | None, messages: list[dict]) -> None:
        self.chat_sessions = _Collection([source] if source else [])
        self.chat_messages = _Collection(messages)


def test_fork_session_rejects_too_many_messages(monkeypatch) -> None:
    async def authorized(*_args, **_kwargs):
        return "user-a", "tenant-a"

    monkeypatch.setattr(sessions, "_authorized_scope", authorized)
    monkeypatch.setattr(sessions, "MAX_FORK_MESSAGES", 2)
    monkeypatch.setattr(
        sessions,
        "get_db",
        lambda: _Db(
            {"_id": "session-1", "title": "t"},
            [{"seq": i, "role": "user", "content": "x"} for i in range(3)],
        ),
    )
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            sessions.fork_session(
                session_id="session-1",
                payload=sessions.SessionFork(user_id="user-a", tenant_id="tenant-a"),
                authorization="Bearer token",
            )
        )
    assert exc.value.status_code == 413


def test_fork_session_excludes_internal_compaction_messages(monkeypatch) -> None:
    async def authorized(*_args, **_kwargs):
        return "user-a", "tenant-a"

    messages = [
        {"seq": 1, "session_id": "session-1", "user_id": "user-a", "tenant_id": "tenant-a", "role": "user", "content": "hello"},
        {"seq": 2, "session_id": "session-1", "user_id": "user-a", "tenant_id": "tenant-a", "role": "assistant", "content": "internal summary", "message_type": "context_summary"},
        {"seq": 3, "session_id": "session-1", "user_id": "user-a", "tenant_id": "tenant-a", "role": "assistant", "content": "compacted text", "compacted": True},
        {"seq": 4, "session_id": "session-1", "user_id": "user-a", "tenant_id": "tenant-a", "role": "assistant", "content": "world"},
    ]
    captured = {}

    def _matches(row, query):
        for key, expected in query.items():
            if isinstance(expected, dict) and "$ne" in expected:
                if row.get(key) == expected["$ne"]:
                    return False
            elif row.get(key) != expected:
                return False
        return True

    class _FilteredCollection(_Collection):
        def find(self, query, *_args, **_kwargs):
            return _Cursor([dict(row) for row in messages if _matches(row, query)])

    async def create_session(*, user_id, tenant_id, title, messages):
        captured["messages"] = messages
        return {"_id": "session-2", "user_id": user_id, "tenant_id": tenant_id, "title": title}

    async def _noop(*_args, **_kwargs):
        return None

    db = _Db({"_id": "session-1", "title": "t"}, [])
    db.chat_messages = _FilteredCollection([])
    db.chat_sessions.update_one = _noop
    monkeypatch.setattr(sessions, "_authorized_scope", authorized)
    monkeypatch.setattr(sessions, "get_db", lambda: db)
    monkeypatch.setattr(
        "app.services.session_persistence_service.session_persistence_service.create_session",
        create_session,
    )

    asyncio.run(
        sessions.fork_session(
            session_id="session-1",
            payload=sessions.SessionFork(user_id="user-a", tenant_id="tenant-a"),
            authorization="Bearer token",
        )
    )
    assert [item["content"] for item in captured["messages"]] == ["hello", "world"]


def test_spawn_background_task_tracks_until_done() -> None:
    async def scenario() -> None:
        gate = asyncio.Event()

        async def work() -> None:
            await gate.wait()

        task = background_tasks.spawn_background_task(work(), name="round19-test")
        assert task in background_tasks._BACKGROUND_TASKS
        gate.set()
        await task
        await asyncio.sleep(0)
        assert task not in background_tasks._BACKGROUND_TASKS

    asyncio.run(scenario())
