"""Size-bounded reads for upstream HTTP response bodies."""

from __future__ import annotations

import json
from typing import Any

MAX_UPSTREAM_JSON_BYTES = 2 * 1024 * 1024


class UpstreamResponseTooLarge(ValueError):
    pass


def read_bounded_bytes(response: Any, *, limit: int = MAX_UPSTREAM_JSON_BYTES) -> bytes:
    chunks: list[bytes] = []
    total = 0
    for chunk in response.iter_bytes():
        total += len(chunk)
        if total > limit:
            raise UpstreamResponseTooLarge("upstream response body exceeds size limit")
        chunks.append(chunk)
    return b"".join(chunks)


def read_bounded_json(response: Any, *, limit: int = MAX_UPSTREAM_JSON_BYTES) -> Any:
    raw = read_bounded_bytes(response, limit=limit)
    return json.loads(raw) if raw else {}


async def read_bounded_bytes_async(response: Any, *, limit: int = MAX_UPSTREAM_JSON_BYTES) -> bytes:
    chunks: list[bytes] = []
    total = 0
    async for chunk in response.aiter_bytes():
        total += len(chunk)
        if total > limit:
            raise UpstreamResponseTooLarge("upstream response body exceeds size limit")
        chunks.append(chunk)
    return b"".join(chunks)


async def read_bounded_json_async(response: Any, *, limit: int = MAX_UPSTREAM_JSON_BYTES) -> Any:
    raw = await read_bounded_bytes_async(response, limit=limit)
    return json.loads(raw) if raw else {}


async def read_bounded_text_async(response: Any, *, limit: int = 2048) -> str:
    """Read at most ``limit`` bytes of a text response, truncating silently."""
    chunks: list[bytes] = []
    total = 0
    async for chunk in response.aiter_bytes():
        if total >= limit:
            break
        piece = chunk[: limit - total]
        chunks.append(piece)
        total += len(piece)
    return b"".join(chunks).decode("utf-8", errors="replace")
