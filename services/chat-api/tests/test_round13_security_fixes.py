from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from app.memory.viewer import build_viewer_context
from app.services import document_parser
from app.services.document_parser import DocumentParserService
from app.services.outbound_url_policy import OutboundURLPolicyError
from app.services.personal_knowledge import lifecycle_client as lifecycle_module
from app.services.personal_knowledge.lifecycle_client import KnowledgeLifecycleClient


def test_viewer_tenant_fails_closed_on_identity_mismatch() -> None:
    assert build_viewer_context({
        "user": {"_id": "u1", "tenant_id": "t1"},
        "session": {"tenant_id": "t2"},
    }).tenant_id == ""
    assert build_viewer_context({
        "user": {"_id": "u1", "tenant_id": "t1"},
        "session": {},
    }).tenant_id == ""
    assert build_viewer_context({
        "user": {"_id": "u1", "tenant_id": "t1"},
        "session": {"tenant_id": "t1"},
    }).tenant_id == "t1"


def test_document_parser_uses_outbound_policy(monkeypatch) -> None:
    calls: list[tuple[str, str, int]] = []

    class _Client:
        def __init__(self, *args, **kwargs):
            assert kwargs.get("follow_redirects") is False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    async def _deny(client, method, url, *, max_bytes=0):
        calls.append((method, url, max_bytes))
        raise OutboundURLPolicyError("blocked")

    monkeypatch.setattr(document_parser.httpx, "AsyncClient", _Client)
    monkeypatch.setattr(document_parser, "request_with_outbound_policy", _deny)
    result = asyncio.run(DocumentParserService()._local_parse_fallback(
        document={}, source_url="http://169.254.169.254/a.pdf", filename="a.pdf", timeout_seconds=5,
    ))
    assert result["ok"] is False
    assert calls and calls[0][0] == "GET"
    assert calls[0][2] == 64 * 1024 * 1024


def test_lifecycle_action_escapes_path_segments(monkeypatch) -> None:
    captured: dict[str, str] = {}

    class _Response:
        status_code = 200
        text = "{}"

        async def aiter_bytes(self):
            yield b'{"data": {"ok": true}}'

    class _Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        @asynccontextmanager
        async def stream(self, method, url, **kwargs):
            captured["url"] = url
            yield _Response()

    monkeypatch.setattr(lifecycle_module, "get_settings", lambda: SimpleNamespace(
        ADMIN_API_BASE_URL="http://admin", ADMIN_BACKEND_SERVICE_TOKEN="token",
    ))
    monkeypatch.setattr(lifecycle_module.httpx, "AsyncClient", _Client)
    asyncio.run(KnowledgeLifecycleClient().action(
        action="../reindex?x=1", tenant_id="t1", owner_user_id="u1", resource_id="doc/1?y=2",
    ))
    assert captured["url"] == (
        "http://admin/api/v1/internal/personal-knowledge/doc%2F1%3Fy%3D2/"
        "..%2Freindex%3Fx%3D1"
    )
