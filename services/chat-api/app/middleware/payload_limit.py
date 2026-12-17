"""Request body bounds for chat-api (size + JSON shape).

Multipart uploads and raw binary streams are skipped here because they are
enforced per endpoint while streaming; everything else is buffered only up to
the limit so oversized JSON/text bodies cannot exhaust memory.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

MAX_BODY_BYTES = 10 * 1024 * 1024
MAX_JSON_DEPTH = 16
MAX_JSON_ARRAY_LENGTH = 10_000
MAX_JSON_STRING_LENGTH = 1024 * 1024
_SKIPPED_CONTENT_TYPES = ("multipart/form-data", "application/octet-stream")


class _ShapeError(Exception):
    pass


def _check_shape(node: Any, depth: int = 1) -> None:
    if depth > MAX_JSON_DEPTH:
        raise _ShapeError(f"JSON nesting exceeds limit (max {MAX_JSON_DEPTH})")
    if isinstance(node, dict):
        for key, value in node.items():
            if len(str(key)) > MAX_JSON_STRING_LENGTH:
                raise _ShapeError(f"JSON key exceeds limit (max {MAX_JSON_STRING_LENGTH})")
            _check_shape(value, depth + 1)
    elif isinstance(node, list):
        if len(node) > MAX_JSON_ARRAY_LENGTH:
            raise _ShapeError(f"JSON array exceeds limit (max {MAX_JSON_ARRAY_LENGTH})")
        for item in node:
            _check_shape(item, depth + 1)
    elif isinstance(node, str):
        if len(node) > MAX_JSON_STRING_LENGTH:
            raise _ShapeError(f"JSON string exceeds limit (max {MAX_JSON_STRING_LENGTH})")


class PayloadLimitMiddleware:
    def __init__(self, app: Callable[[dict[str, Any], Any, Any], Awaitable[None]]) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        content_type = headers.get(b"content-type", b"").decode("latin-1").lower()
        if content_type.startswith(_SKIPPED_CONTENT_TYPES):
            await self.app(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] != "http.request":
                await self._respond(send, 400, "invalid_request_body")
                return
            body.extend(message.get("body", b""))
            if len(body) > MAX_BODY_BYTES:
                await self._respond(send, 413, f"request body exceeds limit ({MAX_BODY_BYTES} bytes)")
                return
            if not message.get("more_body"):
                break

        if "application/json" in content_type:
            try:
                data = json.loads(bytes(body))
            except (json.JSONDecodeError, UnicodeDecodeError):
                data = None
            if data is not None:
                try:
                    _check_shape(data)
                except _ShapeError as exc:
                    await self._respond(send, 422, str(exc))
                    return

        payload = bytes(body)

        body_sent = False

        async def cached_receive() -> dict[str, Any]:
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": payload, "more_body": False}
            # The buffered body is consumed. StreamingResponse.listen_for_disconnect()
            # loops on receive() until http.disconnect; replaying http.request here
            # spins the event loop at 100% CPU. Wait for the real client disconnect
            # instead, matching Starlette's wrapped_receive semantics. Normalize any
            # unexpected message to http.disconnect as a safeguard.
            message = await receive()
            if message["type"] != "http.disconnect":
                return {"type": "http.disconnect"}
            return message

        await self.app(scope, cached_receive, send)

    @staticmethod
    async def _respond(send: Any, status_code: int, detail: str) -> None:
        payload = json.dumps({"detail": detail}).encode("utf-8")
        await send({
            "type": "http.response.start",
            "status": status_code,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(payload)).encode("ascii")),
            ],
        })
        await send({"type": "http.response.body", "body": payload})
