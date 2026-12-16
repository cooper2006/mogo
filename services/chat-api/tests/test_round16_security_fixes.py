from __future__ import annotations

import asyncio

import httpx
import pytest

from app.core import http_limits
from app.dsh_runtime.errors import DshProtocolError
from app.dsh_runtime.transport import HttpKernelHostTransport
from app.enterprise_capabilities.research.progressive import provider_router


class _OversizedResponse:
    async def aiter_bytes(self):
        yield b"x" * (http_limits.MAX_UPSTREAM_JSON_BYTES + 1)


class _TextResponse:
    async def aiter_bytes(self):
        yield b"a" * 5
        yield b"b" * 20


def test_async_json_reader_rejects_oversized_body() -> None:
    with pytest.raises(http_limits.UpstreamResponseTooLarge):
        asyncio.run(http_limits.read_bounded_json_async(_OversizedResponse()))


def test_async_text_reader_truncates_prefix() -> None:
    text = asyncio.run(http_limits.read_bounded_text_async(_TextResponse(), limit=7))
    assert text == "aaaaabb"


def test_progressive_search_provider_drops_oversized_json(monkeypatch) -> None:
    real_client = httpx.AsyncClient

    def response_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * (http_limits.MAX_UPSTREAM_JSON_BYTES + 1))

    def fake_client(**kwargs):
        return real_client(transport=httpx.MockTransport(response_handler), **kwargs)

    monkeypatch.setattr(provider_router.httpx, "AsyncClient", fake_client)
    rows = asyncio.run(
        provider_router.SerperProvider(api_key="test-key").search("audit", max_results=2)
    )
    assert rows == []


def test_dsh_transport_rejects_oversized_host_response() -> None:
    async def run() -> None:
        transport = HttpKernelHostTransport(
            base_url="http://runtime-host",
            transport_factory=lambda _url: httpx.MockTransport(
                lambda _request: httpx.Response(
                    200, content=b"x" * (http_limits.MAX_UPSTREAM_JSON_BYTES + 1)
                )
            ),
        )
        try:
            with pytest.raises(DshProtocolError):
                await transport.request("GET", "/health")
        finally:
            await transport.close()

    asyncio.run(run())
