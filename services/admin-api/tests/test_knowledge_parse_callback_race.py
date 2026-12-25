"""032 — parse callback must not revive chunks of a document deleted mid-callback.

Regression test for the check-then-act race: find_one(deleted_at=None) then
delete_many + insert_many could resurrect soft-deleted chunks. The callback now
atomically claims the document before touching chunks.
"""

from __future__ import annotations

import asyncio
import functools

import pytest

from app.api.routes import knowledge_documents as kd


def async_test(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return asyncio.run(func(*args, **kwargs))
    return wrapper


class _UpdateResult:
    matched_count = 0


class _DocCollection:
    def __init__(self, doc: dict) -> None:
        self.doc = doc

    async def find_one(self, query: dict) -> dict | None:
        return dict(self.doc)

    async def update_one(self, query: dict, update: dict) -> _UpdateResult:
        # Simulate a concurrent DELETE having set deleted_at between the
        # callback's find_one and its claim update.
        return _UpdateResult()


class _ChunkCollection:
    def __init__(self) -> None:
        self.deleted = False
        self.inserted = False

    async def delete_many(self, query: dict) -> None:
        self.deleted = True

    async def insert_many(self, rows: list, ordered: bool = False) -> None:
        self.inserted = True


class _FakeDB:
    def __init__(self, doc: dict, chunks: _ChunkCollection) -> None:
        self.doc = doc
        self.chunks = chunks

    def __getitem__(self, name: str):
        if name == kd.COLLECTION:
            return _DocCollection(self.doc)
        return self.chunks


@async_test
async def test_parse_callback_skips_chunk_rebuild_when_document_deleted(monkeypatch):
    doc = {"_id": "d1", "tenant_id": "t1", "parse_job_id": "j1", "deleted_at": None, "storage_type": "local"}
    chunks = _ChunkCollection()
    monkeypatch.setattr(kd, "get_db", lambda: _FakeDB(doc, chunks))
    monkeypatch.setattr(kd.settings, "document_processing_callback_token", "test-token")

    payload = kd.ParseCallbackPayload(jobId="j1", status="succeeded", chunksKey="k")
    result = await kd.document_parse_callback("d1", payload, "Bearer test-token")
    assert result == {"success": True}
    assert not chunks.deleted, "must not delete chunks after losing the claim"
    assert not chunks.inserted, "must not insert chunks after losing the claim"


@async_test
async def test_parse_callback_ignores_late_failure_after_succeeded(monkeypatch):
    doc = {"_id": "d1", "tenant_id": "t1", "parse_job_id": "j1", "parse_status": "succeeded", "deleted_at": None, "storage_type": "local"}
    chunks = _ChunkCollection()
    monkeypatch.setattr(kd, "get_db", lambda: _FakeDB(doc, chunks))
    monkeypatch.setattr(kd.settings, "document_processing_callback_token", "test-token")

    payload = kd.ParseCallbackPayload(jobId="j1", status="failed", error="late failure")
    result = await kd.document_parse_callback("d1", payload, "Bearer test-token")
    assert result == {"success": True}
    assert not chunks.deleted and not chunks.inserted
    assert doc["parse_status"] == "succeeded"


@async_test
async def test_index_callback_ignores_late_failure_after_succeeded(monkeypatch):
    doc = {"_id": "d1", "tenant_id": "t1", "index_job_id": "j1", "index_status": "succeeded", "deleted_at": None}

    class _TerminalCollection:
        def __init__(self, doc: dict) -> None:
            self.doc = doc
            self.queries: list[dict] = []

        async def find_one(self, query: dict) -> dict | None:
            return dict(self.doc)

        async def update_one(self, query: dict, update: dict) -> _UpdateResult:
            self.queries.append(query)
            return _UpdateResult()

    class _DB:
        def __init__(self, doc: dict) -> None:
            self.col = _TerminalCollection(doc)
            self.knowledge_resources = self.col

        def __getitem__(self, name: str):
            return self.col

    db = _DB(doc)
    monkeypatch.setattr(kd, "get_db", lambda: db)
    monkeypatch.setattr(kd.settings, "document_processing_callback_token", "test-token")
    payload = kd.IndexCallbackPayload(jobId="j1", status="failed", error="late failure")
    result = await kd.document_index_callback("d1", payload, "Bearer test-token")
    assert result == {"success": True}
    assert db.col.queries and db.col.queries[0]["index_status"] == {"$nin": ["succeeded", "failed"]}
