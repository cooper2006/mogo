"""Tests for the bounded JSON/form control-plane middleware."""

from __future__ import annotations

import asyncio
import json

from app.json_body_limit import JsonBodyLimitMiddleware, MAX_JSON_BODY_BYTES


def _run(scope, chunks):
    sent: list[dict] = []
    seen: list[dict] = []
    pending = list(chunks)

    async def receive():
        if pending:
            body = pending.pop(0)
            return {"type": "http.request", "body": body, "more_body": bool(pending)}
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    async def app(inner_scope, inner_receive, inner_send):
        body = b""
        while True:
            message = await inner_receive()
            body += message.get("body", b"")
            if not message.get("more_body"):
                break
        seen.append({"scope": inner_scope, "body": body})
        await inner_send({"type": "http.response.start", "status": 200, "headers": []})
        await inner_send({"type": "http.response.body", "body": b"ok"})

    middleware = JsonBodyLimitMiddleware(app)
    asyncio.run(middleware(scope, receive, send))
    return sent, seen


def _scope(content_type: str, length: int | None = None) -> dict:
    headers = [(b"content-type", content_type.encode("ascii"))]
    if length is not None:
        headers.append((b"content-length", str(length).encode("ascii")))
    return {"type": "http", "method": "POST", "path": "/v1/jobs", "headers": headers}


def test_declared_json_body_over_limit_returns_413() -> None:
    sent, seen = _run(_scope("application/json", MAX_JSON_BODY_BYTES + 1), [b"{}"])
    assert sent[0]["status"] == 413
    assert json.loads(sent[1]["body"])["detail"] == "request body exceeds limit"
    assert seen == []


def test_streamed_json_body_over_limit_returns_413() -> None:
    chunk = b"x" * (MAX_JSON_BODY_BYTES // 2 + 1)
    sent, seen = _run(_scope("application/json"), [chunk, chunk])
    assert sent[0]["status"] == 413
    assert seen == []


def test_non_json_upload_is_not_buffered_and_not_limited() -> None:
    sent, seen = _run(_scope("multipart/form-data; boundary=x"), [b"x" * (MAX_JSON_BODY_BYTES + 10)])
    assert sent[0]["status"] == 200
    assert len(seen[0]["body"]) == MAX_JSON_BODY_BYTES + 10


def test_small_json_body_is_replayed_to_app() -> None:
    sent, seen = _run(_scope("application/json"), [b'{"a":', b"1}"])
    assert sent[0]["status"] == 200
    assert seen[0]["body"] == b'{"a":1}'
