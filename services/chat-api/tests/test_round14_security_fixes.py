"""Round 14: outbound A2A response bounds and no redirects."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from app.a2a import outbound


class _FakeStream:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def aiter_bytes(self):
        yield b"x" * (outbound.MAX_A2A_RESPONSE_BYTES + 1)


class _FakeClient:
    def __init__(self, **kwargs):
        assert kwargs["follow_redirects"] is False
        self.kwargs = kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    def stream(self, *args, **kwargs):
        return _FakeStream()


def test_a2a_transport_disables_redirects_and_bounds_response(monkeypatch) -> None:
    monkeypatch.setattr(outbound, "agent_endpoints", lambda: {"agent": "https://agent.example/rpc"})
    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    transport = outbound.build_transport()
    with pytest.raises(ValueError, match="exceeds size limit"):
        asyncio.run(transport("agent", "message/send", {}, 30))
