"""Round 14: external search URL guard, bounded sandbox/import and eval reads."""

from __future__ import annotations

import asyncio
import io
import json

import pytest
from fastapi import HTTPException

from app.api.routes import sandbox_images
from app.core.http_limits import MAX_RESPONSE_BYTES
from app.services import external_search_provider as esp
from app.services.eval_gate import executor as ex


def test_external_search_uses_public_opener(monkeypatch) -> None:
    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, limit=-1):
            return b"{}"

    calls: list[str] = []

    def _open(request, *, timeout, context=None):
        calls.append(request.full_url)
        return _Response()

    monkeypatch.setattr(esp, "open_public_url", _open)
    assert esp._get_json("https://search.example/api", {}) == {}
    assert esp._post_json("https://search.example/api", {}, {}) == {}
    assert calls == ["https://search.example/api?", "https://search.example/api"]


def test_eval_gate_bounds_oversized_response(monkeypatch) -> None:
    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, limit=-1):
            return b"x" * (MAX_RESPONSE_BYTES + 1)

    monkeypatch.setattr(ex, "open_no_redirect_url", lambda *a, **k: _Response())
    with pytest.raises(ex.GatewayError, match="大小限制"):
        ex._call_gateway_blocking("q", tenant_id="t1")


def test_sandbox_import_rejects_oversized_response(monkeypatch) -> None:
    class _Response:
        status_code = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def aiter_bytes(self):
            yield b"x" * (MAX_RESPONSE_BYTES + 1)

    class _Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def stream(self, *args, **kwargs):
            return _Response()

    class _Request:
        async def stream(self):
            yield b"archive"

    monkeypatch.setattr(sandbox_images, "_connection", lambda: ("http://manager", {}))
    monkeypatch.setattr(sandbox_images.httpx, "AsyncClient", _Client)
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(sandbox_images.import_archive(_Request(), {}))
    assert exc_info.value.status_code == 502
