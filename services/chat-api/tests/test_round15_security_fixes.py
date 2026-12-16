"""Round 15: outbound redirect refusal and bounded upstream reads."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from fastapi import HTTPException

from app.api.endpoints import token_usage
from app.core.http_limits import (
    MAX_UPSTREAM_JSON_BYTES,
    UpstreamResponseTooLarge,
    read_bounded_bytes,
    read_bounded_bytes_async,
)
from app.services.skillhub import SkillHubClient, SkillHubError, parse_skillhub_coordinate


def test_skillhub_download_refuses_redirect(monkeypatch) -> None:
    observed: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        observed.append(request)
        return httpx.Response(302, headers={"location": "https://evil.example/archive.zip"})

    transport = httpx.MockTransport(handler)
    client = SkillHubClient(
        base_url="https://api.skillhub.test",
        client_factory=lambda **kwargs: httpx.AsyncClient(transport=transport, **kwargs),
    )
    with pytest.raises(SkillHubError) as caught:
        asyncio.run(client.download(parse_skillhub_coordinate("@owner/birdwatching", "1.0.0")))
    assert caught.value.code == "skillhub_unavailable"
    assert len(observed) == 1


def test_read_bounded_helpers_reject_oversized_bodies() -> None:
    class _SyncResponse:
        def iter_bytes(self):
            yield b"x" * (MAX_UPSTREAM_JSON_BYTES + 1)

    class _AsyncResponse:
        async def aiter_bytes(self):
            yield b"x" * (MAX_UPSTREAM_JSON_BYTES + 1)

    with pytest.raises(UpstreamResponseTooLarge):
        read_bounded_bytes(_SyncResponse())
    with pytest.raises(UpstreamResponseTooLarge):
        asyncio.run(read_bounded_bytes_async(_AsyncResponse()))


def test_token_usage_fails_closed_without_authenticated_user_id(monkeypatch) -> None:
    async def _resolve(_authorization):
        return {"session": {}, "user": {}, "tenant_id": "tenant-a"}

    monkeypatch.setattr(token_usage, "_resolve_session_user", _resolve)
    with pytest.raises(HTTPException) as caught:
        asyncio.run(
            token_usage.list_token_usage(
                user_id="victim",
                tenant_id="tenant-b",
                offset=0,
                limit=20,
                q="",
                stage="",
                status="",
                authorization="Bearer token",
            )
        )
    assert caught.value.status_code == 401
