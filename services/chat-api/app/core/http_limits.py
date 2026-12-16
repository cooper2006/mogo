"""Size-bounded reads for upstream HTTP response bodies."""

from __future__ import annotations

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


async def read_bounded_bytes_async(response: Any, *, limit: int = MAX_UPSTREAM_JSON_BYTES) -> bytes:
    chunks: list[bytes] = []
    total = 0
    async for chunk in response.aiter_bytes():
        total += len(chunk)
        if total > limit:
            raise UpstreamResponseTooLarge("upstream response body exceeds size limit")
        chunks.append(chunk)
    return b"".join(chunks)
