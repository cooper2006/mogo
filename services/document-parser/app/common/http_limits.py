"""Outbound HTTP helpers: refuse redirects and bound response reads."""

from __future__ import annotations

import urllib.error
import urllib.request
from typing import Any

MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.URLError(f"refusing to follow redirect: {newurl}")


def open_no_redirect_url(
    request: urllib.request.Request, *, timeout: float, bypass_proxy: bool = False
):
    handlers: list[Any] = [_NoRedirectHandler()]
    if bypass_proxy:
        # Internal endpoints must never inherit a desktop HTTP proxy.
        handlers.append(urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    return opener.open(request, timeout=timeout)


def read_bounded(response: Any, *, limit: int = MAX_RESPONSE_BYTES) -> bytes:
    try:
        raw = response.read(limit + 1)
    except TypeError:  # minimal response doubles expose read() without a size hint
        raw = response.read()
    if raw is None:
        raw = b""
    if len(raw) > limit:
        raise ValueError("upstream response body exceeds size limit")
    return raw


def read_error_detail(error: Exception, *, limit: int = 2048) -> str:
    try:
        raw = error.read(limit)
    except TypeError:
        try:
            raw = error.read()
        except Exception:
            raw = b""
    except Exception:
        raw = b""
    if raw is None:
        raw = b""
    return bytes(raw[:limit]).decode("utf-8", errors="replace")