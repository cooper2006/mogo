"""Bounds on bodies read from upstream HTTP responses."""

from __future__ import annotations

from typing import Any

MAX_RESPONSE_BYTES = 2 * 1024 * 1024


def read_bounded(body: Any, *, limit: int = MAX_RESPONSE_BYTES) -> bytes:
    try:
        raw = body.read(limit + 1)
    except TypeError:  # minimal response doubles expose read() without a size hint
        raw = body.read()
    if raw is None:
        # some test doubles populate .content on read() and return None
        raw = getattr(body, "content", b"") or b""
    if len(raw) > limit:
        raise ValueError("upstream response body exceeds size limit")
    return raw
