"""Bounds on bodies read from upstream HTTP responses."""

from __future__ import annotations

import urllib.error
import urllib.request
from typing import Any

MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.URLError(f"refusing to follow redirect: {newurl}")


def open_no_redirect_url(request: urllib.request.Request, *, timeout: float):
    opener = urllib.request.build_opener(_NoRedirectHandler())
    return opener.open(request, timeout=timeout)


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
