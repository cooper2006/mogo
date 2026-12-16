"""Bound JSON/form request bodies on the sandbox-manager control plane.

Raw upload and streaming routes use other content types and remain streamed by
their own handlers. Only application/json and urlencoded bodies are buffered.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

MAX_JSON_BODY_BYTES = 1024 * 1024
_LIMITED_TYPES = ("application/json", "application/x-www-form-urlencoded")


class JsonBodyLimitMiddleware:
    def __init__(self, app: Callable[[dict[str, Any], Any, Any], Awaitable[None]]) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        content_type = headers.get(b"content-type", b"").decode("latin-1").lower()
        if not content_type.startswith(_LIMITED_TYPES):
            await self.app(scope, receive, send)
            return

        declared = headers.get(b"content-length")
        if declared is not None:
            try:
                if int(declared) > MAX_JSON_BODY_BYTES:
                    await self._reject(send)
                    return
            except ValueError:
                await self._invalid(send)
                return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] != "http.request":
                await self._invalid(send)
                return
            body.extend(message.get("body", b""))
            if len(body) > MAX_JSON_BODY_BYTES:
                await self._reject(send)
                return
            if not message.get("more_body", False):
                break

        payload = bytes(body)

        async def cached_receive() -> dict[str, Any]:
            return {"type": "http.request", "body": payload, "more_body": False}

        await self.app(scope, cached_receive, send)

    @staticmethod
    async def _reject(send: Any) -> None:
        await JsonBodyLimitMiddleware._respond(send, 413, "request body exceeds limit")

    @staticmethod
    async def _invalid(send: Any) -> None:
        await JsonBodyLimitMiddleware._respond(send, 400, "invalid request body")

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
