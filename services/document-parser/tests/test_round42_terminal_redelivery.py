"""Round 42: terminal job redelivery must not re-run work or duplicate callbacks."""

from __future__ import annotations

import importlib.util
import sys
import types
from types import SimpleNamespace

import pytest


def _install_celery_stub() -> None:
    if importlib.util.find_spec("celery") is not None:
        return
    celery = types.ModuleType("celery")

    class _Request(dict):
        retries = 0

    class Task:
        def __init__(self) -> None:
            self.request = _Request()
            self.max_retries = 3

        def __call__(self, *args, **kwargs):
            return self.run(*args, **kwargs)

        def apply_async(self, args=None, kwargs=None, **options):
            return None

        def retry(self, exc=None, countdown=None, **kwargs):
            raise RuntimeError("retry-signalled")

    class Celery:
        def __init__(self, name, broker=None, backend=None, include=None) -> None:
            self.conf = types.SimpleNamespace(update=lambda **kwargs: None)

        def task(self, *args, **kwargs):
            def decorator(fn):
                base = kwargs.get("base", Task)
                task = base()
                task.max_retries = kwargs.get("max_retries", 3)
                task.run = fn.__get__(task, base)
                return task
            return decorator

    celery.Task = Task
    celery.Celery = Celery
    sys.modules["celery"] = celery


_install_celery_stub()


class _CollectionFake:
    def __init__(self) -> None:
        self.row = {"jobId": "job-1", "status": "queued", "attempts": 0, "progress": 0}

    def update_one(self, query, update):
        if not self._matches(query):
            return SimpleNamespace(matched_count=0)
        for key, value in update.get("$set", {}).items():
            self.row[key] = value
        for key, value in update.get("$inc", {}).items():
            self.row[key] = self.row.get(key, 0) + value
        return SimpleNamespace(matched_count=1)

    def _matches(self, query) -> bool:
        for key, expected in query.items():
            value = self.row.get(key)
            if isinstance(expected, dict):
                if "$nin" in expected and value in expected["$nin"]:
                    return False
                if "$ne" in expected and value == expected["$ne"]:
                    return False
            elif value != expected:
                return False
        return True


def test_mark_job_running_returns_false_for_terminal_job(monkeypatch) -> None:
    from app.repositories import job_repository

    collection = _CollectionFake()
    monkeypatch.setattr(job_repository, "_collection", lambda: collection)
    assert job_repository.mark_job_running("job-1") is True
    job_repository.mark_job_succeeded("job-1", {"ok": True})
    assert job_repository.mark_job_running("job-1") is False
    assert collection.row["status"] == "succeeded"


def test_update_job_progress_ignores_terminal_job(monkeypatch) -> None:
    from app.repositories import job_repository

    collection = _CollectionFake()
    monkeypatch.setattr(job_repository, "_collection", lambda: collection)
    job_repository.mark_job_succeeded("job-1", {"ok": True})
    progress = collection.row["progress"]
    job_repository.update_job_progress("job-1", 25)
    assert collection.row["progress"] == progress
    assert collection.row["status"] == "succeeded"


_PAYLOAD = {
    "documentId": "doc-1",
    "source": {"storageKey": "uploads/file.pdf"},
    "artifacts": {"storagePrefix": "parsed"},
    "callback": {
        "url": "http://127.0.0.1:8101/api/v1/knowledge/documents/callback",
        "token": "cb-token",
    },
}


def test_terminal_redelivery_skips_parse_and_callback(monkeypatch) -> None:
    from app.tasks import document_parsing as task_module

    called: list = []
    monkeypatch.setattr(task_module, "mark_job_running", lambda job_id: False)
    monkeypatch.setattr(task_module, "run_document_parse", lambda *a: called.append("parse"))
    monkeypatch.setattr(task_module, "post_parse_failure_callback", lambda *a: called.append("fail-cb"))

    task_module.document_parse_task("job-1", _PAYLOAD)
    assert called == []
