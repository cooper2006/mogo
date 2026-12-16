"""Round 17: Weaviate requests refuse redirects and bound response bodies."""

from __future__ import annotations

import urllib.request

import pytest

from app.common import http_limits
from app.services import vector_store
from app.services.vector_store import WeaviateVectorStore


def test_bypass_proxy_installs_empty_proxy_handler(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class _Opener:
        def open(self, _request, timeout):
            captured["timeout"] = timeout
            return "response"

    def _build_opener(*handlers):
        captured["handlers"] = handlers
        return _Opener()

    monkeypatch.setattr(urllib.request, "build_opener", _build_opener)
    result = http_limits.open_no_redirect_url(
        urllib.request.Request("http://weaviate.internal/v1/schema"),
        timeout=30,
        bypass_proxy=True,
    )
    assert result == "response"
    handlers = captured["handlers"]
    assert any(isinstance(handler, urllib.request.ProxyHandler) for handler in handlers)
    assert any(isinstance(handler, http_limits._NoRedirectHandler) for handler in handlers)


def test_vector_store_uses_no_redirect_bounded_request(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class _OversizeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def read(self, size=-1):
            if size is None or size < 0:
                return b"x" * (http_limits.MAX_RESPONSE_BYTES + 1)
            return b"x" * min(size, http_limits.MAX_RESPONSE_BYTES + 1)

    def _fake_open(request, *, timeout, bypass_proxy=False):
        captured["request"] = request
        captured["timeout"] = timeout
        captured["bypass_proxy"] = bypass_proxy
        return _OversizeResponse()

    monkeypatch.setattr(vector_store, "open_no_redirect_url", _fake_open)
    store = WeaviateVectorStore({"endpoint": "http://weaviate.internal"})
    with pytest.raises(ValueError, match="size limit"):
        store.ensure_schema()
    assert captured["bypass_proxy"] is True
    assert captured["timeout"] == 30
