"""Round 15: no-redirect bounded reads and tenant-scoped lookups."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.api.routes import directory
from app.api.routes import knowledge_documents
from app.core.http_limits import MAX_RESPONSE_BYTES
from app.services import tenant_purge
from app.services.templates import publish as publish_mod


def test_publish_employee_tool_refs_are_tenant_scoped(monkeypatch) -> None:
    filters: list[dict] = []

    class _Tools:
        async def find_one(self, query, *args, **kwargs):
            filters.append(dict(query))
            return None

    class _DB:
        def __getitem__(self, name):
            return _Tools()

    monkeypatch.setattr(publish_mod, "get_db", lambda: _DB())
    template = SimpleNamespace(
        tenant_id="tenant-a",
        content={"capabilities": {"tools": ["tool-1"]}},
    )
    with pytest.raises(publish_mod.PublishBlocked):
        asyncio.run(publish_mod._validate_employee_refs(template))
    assert len(filters) == 2
    assert all(query.get("tenant_id") == "tenant-a" for query in filters)


def test_tenant_purge_vector_delete_uses_bounded_no_redirect_request(monkeypatch) -> None:
    class _Cursor:
        async def __aiter__(self):
            yield {"tenant_id": "tenant-a", "document_id": "doc-1"}

    class _Docs:
        def find(self, *args, **kwargs):
            return _Cursor()

    class _DB:
        def __getitem__(self, name):
            return _Docs()

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size=-1):
            reads.append(size)
            return b"ok"

    reads: list[int] = []
    opened: list[str] = []

    def _open(request, *, timeout):
        opened.append(request.full_url)
        return _Response()

    monkeypatch.setattr(tenant_purge, "get_db", lambda: _DB())
    monkeypatch.setattr(tenant_purge, "open_no_redirect_url", _open)
    monkeypatch.setattr(tenant_purge.settings, "document_processing_service_token", "tok", raising=False)
    monkeypatch.setattr(tenant_purge.settings, "document_processing_base_url", "http://parser.internal", raising=False)

    asyncio.run(tenant_purge._phase_vectors("tenant-a"))
    assert opened == ["http://parser.internal/api/v1/vectors/documents/deletion"]
    assert reads == [MAX_RESPONSE_BYTES + 1]


def test_document_soft_delete_vector_request_uses_live_endpoint(monkeypatch) -> None:
    opened: list[str] = []

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size=-1):
            return b'{"deleted": 3}'

    def _open(request, *, timeout):
        opened.append(request.full_url)
        assert request.get_header("Authorization") == "Bearer tok"
        return _Response()

    monkeypatch.setattr(knowledge_documents, "open_no_redirect_url", _open)
    monkeypatch.setattr(knowledge_documents.settings, "document_processing_service_token", "tok", raising=False)
    monkeypatch.setattr(knowledge_documents.settings, "document_processing_base_url", "http://parser.internal", raising=False)

    result = knowledge_documents._request_document_vector_delete(
        {"_id": "doc-1", "tenant_id": "tenant-a"}, {}
    )
    assert opened == ["http://parser.internal/api/v1/vectors/documents/deletion"]
    assert result == {"deleted": 3}


def test_directory_enable_user_update_is_tenant_scoped(monkeypatch) -> None:
    user_id = "64b7f0f2f1a2b3c4d5e6f708a9b0c1d2"
    updates: list[dict] = []

    class _Users:
        async def find_one(self, query, *args, **kwargs):
            return {"_id": query["_id"], "tenant_id": query.get("tenant_id")}

        async def update_one(self, query, update, *args, **kwargs):
            updates.append(dict(query))

    class _DB:
        def __getitem__(self, name):
            return _Users()

    async def _noop_audit(*args, **kwargs):
        return None

    monkeypatch.setattr(directory, "get_db", lambda: _DB())
    monkeypatch.setattr(directory, "_write_audit", _noop_audit)
    result = asyncio.run(directory.enable_user(user_id, {"tenant_id": "tenant-a", "username": "admin"}))
    assert result == {"success": True}
    assert updates == [{"_id": user_id, "tenant_id": "tenant-a"}]
