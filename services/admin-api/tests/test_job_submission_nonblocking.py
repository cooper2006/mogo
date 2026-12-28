"""Blocking job submission helpers must not stall the async event loop."""

import threading
from types import SimpleNamespace

import pytest

from app.services import graph_jobs, tenant_purge, wiki_jobs


class _UpdateResult:
    def __init__(self, matched: int) -> None:
        self.matched_count = matched


class _Documents:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def insert_one(self, doc: dict) -> None:
        self.rows.append(dict(doc))

    @staticmethod
    def _matches(row: dict, selector: dict) -> bool:
        for key, expected in selector.items():
            if key == "$or":
                if not any(all(row.get(k) == v for k, v in branch.items()) for branch in expected):
                    return False
            elif isinstance(expected, dict) and "$nin" in expected:
                if row.get(key) in expected["$nin"]:
                    return False
            elif row.get(key) != expected:
                return False
        return True

    async def find_one(self, selector: dict, projection: dict | None = None) -> dict | None:
        for row in self.rows:
            if self._matches(row, selector):
                return dict(row)
        return None

    async def update_one(self, selector: dict, update: dict) -> _UpdateResult:
        for row in self.rows:
            if self._matches(row, selector):
                row.update(update.get("$set", {}))
                return _UpdateResult(1)
        return _UpdateResult(0)


class _Database:
    def __init__(self) -> None:
        self.knowledge_documents = _Documents()

    def __getitem__(self, name: str) -> _Documents:
        return self.knowledge_documents


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_wiki_and_graph_submissions_run_off_event_loop(monkeypatch):
    threads = []
    db = _Database()
    monkeypatch.setattr(wiki_jobs, "get_db", lambda: db)
    monkeypatch.setattr(graph_jobs, "get_db", lambda: db)
    monkeypatch.setattr(wiki_jobs, "_submit", lambda doc, cfg: threads.append(threading.current_thread()) or "wiki-job")
    monkeypatch.setattr(graph_jobs, "_submit", lambda doc, cfg: threads.append(threading.current_thread()) or "graph-job")
    document = {
        "_id": "doc-1", "tenant_id": "tenant-1", "scope": "organization",
        "status": "indexed", "deleted_at": None, "active_generation_id": "g1",
    }
    db.knowledge_documents.insert_one(document)

    assert await wiki_jobs.enqueue_wiki(document, {"wiki": {"enabled": True}}, automatic=False) == "wiki-job"
    assert await graph_jobs.enqueue_graph(document, {"graph": {"enabled": True}}, automatic=False) == "graph-job"
    assert len(threads) == 2
    assert all(thread is not threading.main_thread() for thread in threads)


@pytest.mark.anyio
async def test_tenant_purge_vector_deletes_run_off_event_loop(monkeypatch):
    calls: list[tuple[str, threading.Thread]] = []

    def _find(selector, projection):
        async def _iter():
            yield {"document_id": "doc-1"}
            yield {"document_id": "doc-2"}
        return _iter()

    class _DB:
        def __getitem__(self, name):
            return SimpleNamespace(find=_find)

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size=-1):
            return b"{}"

    def _open(request, *, timeout):
        calls.append((request.full_url, threading.current_thread()))
        return _Response()

    monkeypatch.setattr(tenant_purge, "get_db", lambda: _DB())
    monkeypatch.setattr(tenant_purge, "open_no_redirect_url", _open)
    monkeypatch.setattr(tenant_purge.settings, "document_processing_service_token", "tok", raising=False)
    monkeypatch.setattr(tenant_purge.settings, "document_processing_base_url", "http://parser.internal", raising=False)

    await tenant_purge._phase_vectors("tenant-1")

    assert [url for url, _ in calls] == [
        "http://parser.internal/api/v1/vectors/documents/deletion",
        "http://parser.internal/api/v1/vectors/documents/deletion",
    ]
    assert all(thread is not threading.main_thread() for _, thread in calls)
