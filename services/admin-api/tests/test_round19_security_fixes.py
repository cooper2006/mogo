"""Round 19: admin payload limit middleware wiring and upload content-type bypass."""

from __future__ import annotations

import asyncio

from app.main import create_app
from app.middleware.payload_limit import PayloadLimitMiddleware


def test_payload_limit_middleware_is_registered() -> None:
    app = create_app()
    assert any(
        getattr(item, "cls", None) is PayloadLimitMiddleware for item in app.user_middleware
    )


def _scope(content_type: bytes, path: str = "/api/v1/admin/skills") -> dict:
    return {
        "type": "http",
        "method": "POST",
        "path": path,
        "headers": [(b"content-type", content_type)],
    }


def test_payload_limit_middleware_skips_upload_content_types() -> None:
    called: list[str] = []

    async def downstream(scope, receive, send):
        called.append(scope["path"])

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(_message):
        pass

    middleware = PayloadLimitMiddleware(downstream)
    asyncio.run(middleware(_scope(b"multipart/form-data; boundary=x"), receive, send))
    asyncio.run(middleware(_scope(b"application/octet-stream"), receive, send))
    assert called == ["/api/v1/admin/skills", "/api/v1/admin/skills"]


def test_payload_limit_middleware_still_rejects_oversized_json() -> None:
    called: list[str] = []
    messages: list[dict] = []

    async def downstream(scope, receive, send):
        called.append(scope["path"])

    async def receive():
        return {"type": "http.request", "body": b"x" * (11 * 1024 * 1024), "more_body": False}

    async def send(message):
        messages.append(message)

    middleware = PayloadLimitMiddleware(downstream)
    asyncio.run(middleware(_scope(b"application/json"), receive, send))
    assert called == []
    assert any(
        message.get("status") == 413
        for message in messages
        if message.get("type") == "http.response.start"
    )
