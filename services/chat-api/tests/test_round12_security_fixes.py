from __future__ import annotations

import asyncio
import json

import pytest
from fastapi import HTTPException
from app.api.endpoints import dsh_plugins
from app.api.principal import ApiPrincipal
from app.middleware.payload_limit import MAX_BODY_BYTES, MAX_JSON_DEPTH, PayloadLimitMiddleware


async def _call_middleware(body: bytes, content_type: bytes, more_chunks: bool = False):
    received: list[bytes] = []
    responses: list[dict] = []

    async def app(scope, receive, send):
        message = await receive()
        received.append(message.get("body", b""))

    async def receive():
        if more_chunks:
            return {"type": "http.request", "body": body[:10], "more_body": True}
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        responses.append(message)

    middleware = PayloadLimitMiddleware(app)
    scope = {"type": "http", "method": "POST", "path": "/x", "headers": [(b"content-type", content_type)]}
    await middleware(scope, receive, send)
    return received, responses


def test_payload_limit_rejects_oversized_json() -> None:
    received, responses = asyncio.run(
        _call_middleware(b"{" + b" " * (MAX_BODY_BYTES + 1) + b"}", b"application/json")
    )
    assert received == []
    assert responses[0]["status"] == 413


def test_payload_limit_checks_json_depth() -> None:
    deep = json.dumps(json.loads("[" * (MAX_JSON_DEPTH + 3) + "0" + "]" * (MAX_JSON_DEPTH + 3))).encode()
    _, responses = asyncio.run(_call_middleware(deep, b"application/json"))
    assert responses[0]["status"] == 422


def test_payload_limit_skips_multipart_and_caches_body() -> None:
    body = b"x" * 1024
    received, responses = asyncio.run(_call_middleware(body, b"multipart/form-data; boundary=a"))
    assert responses == []
    assert received == [body]


def test_personal_plugin_actions_require_execution(monkeypatch) -> None:
    principal = ApiPrincipal(kind="end_user", tenant_id="t1", user_id="u1")
    calls: list[tuple[str, str]] = []

    async def deny(principal, owner) -> None:
        calls.append((principal.user_id, owner))
        raise HTTPException(status_code=403, detail="plugin_runtime_access_denied")

    monkeypatch.setattr(dsh_plugins, "_require_personal_execution", deny)

    with pytest.raises(HTTPException) as error:
        asyncio.run(dsh_plugins.verify_plugin("personal", "p1", principal))
    assert error.value.status_code == 403

    with pytest.raises(HTTPException) as error:
        asyncio.run(dsh_plugins.set_plugin_enabled("personal", "p1", dsh_plugins.EnabledRequest(enabled=True), principal))
    assert error.value.status_code == 403

    class _File:
        filename = "x.tgz"

    with pytest.raises(HTTPException) as error:
        asyncio.run(dsh_plugins.upload_plugin("personal", _File(), principal))
    assert error.value.status_code == 403
    assert len(calls) == 3


def test_payload_limit_cached_receive_waits_for_disconnect() -> None:
    """Regression: replaying http.request forever spins StreamingResponse.listen_for_disconnect at 100% CPU."""
    receive_calls = 0

    async def receive():
        nonlocal receive_calls
        receive_calls += 1
        if receive_calls == 1:
            return {"type": "http.request", "body": b"", "more_body": False}
        return {"type": "http.disconnect"}

    seen: list[str] = []

    async def app(scope, receive, send):
        seen.append((await receive())["type"])
        seen.append((await receive())["type"])

    async def send(message):
        pass

    middleware = PayloadLimitMiddleware(app)
    scope = {"type": "http", "method": "GET", "path": "/stream", "headers": []}
    asyncio.run(middleware(scope, receive, send))
    assert seen == ["http.request", "http.disconnect"]
    assert receive_calls == 2
