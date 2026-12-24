"""Regression tests for terminal-state CAS in job status transitions."""

from __future__ import annotations

from types import SimpleNamespace

from app.repositories import job_repository


class CollectionFake:
    def __init__(self) -> None:
        self.row = {"jobId": "job-1", "status": "queued", "attempts": 0}
        self.updates: list[dict] = []

    def update_one(self, query: dict, update: dict):
        if not _matches(self.row, query):
            return SimpleNamespace(matched_count=0)
        self.updates.append(query)
        for key, value in update.get("$set", {}).items():
            self.row[key] = value
        for key, value in update.get("$inc", {}).items():
            self.row[key] = self.row.get(key, 0) + value
        return SimpleNamespace(matched_count=1)


def _matches(row: dict, query: dict) -> bool:
    for key, expected in query.items():
        value = row.get(key)
        if isinstance(expected, dict):
            if "$nin" in expected and value in expected["$nin"]:
                return False
            if "$ne" in expected and value == expected["$ne"]:
                return False
        elif value != expected:
            return False
    return True


def test_redelivered_job_cannot_revert_terminal_state(monkeypatch) -> None:
    collection = CollectionFake()
    monkeypatch.setattr(job_repository, "_collection", lambda: collection)
    job_repository.mark_job_running("job-1")
    assert collection.row["status"] == "running"
    assert collection.row["attempts"] == 1
    job_repository.mark_job_succeeded("job-1", {"ok": True})
    assert collection.row["status"] == "succeeded"
    update_count = len(collection.updates)
    job_repository.mark_job_running("job-1")
    job_repository.mark_job_failed("job-1", "late failure")
    job_repository.mark_job_succeeded("job-1", {"other": True})
    assert collection.row["status"] == "succeeded"
    assert collection.row["attempts"] == 1
    assert collection.row["result"] == {"ok": True}
    assert len(collection.updates) == update_count


def test_failed_job_cannot_be_restarted_by_late_running_transition(monkeypatch) -> None:
    collection = CollectionFake()
    monkeypatch.setattr(job_repository, "_collection", lambda: collection)
    job_repository.mark_job_failed("job-1", "fatal")
    assert collection.row["status"] == "failed"
    job_repository.mark_job_running("job-1")
    assert collection.row["status"] == "failed"
    assert collection.row["attempts"] == 0
