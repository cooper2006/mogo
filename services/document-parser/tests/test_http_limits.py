"""Bounded response reads and redirect refusal helpers for document-parser."""

from __future__ import annotations

import urllib.error
import urllib.request

import pytest

from app.common import http_limits


def test_no_redirect_handler_refuses_redirect() -> None:
    handler = http_limits._NoRedirectHandler()
    request = urllib.request.Request("https://callback.example/api")
    with pytest.raises(urllib.error.URLError) as caught:
        handler.redirect_request(request, None, 302, "Found", {}, "https://evil.example/")
    assert "redirect" in str(caught.value)


def test_read_bounded_rejects_oversized_response() -> None:
    class _Response:
        def read(self, size=-1):
            return b"x" * (size if size and size > 0 else 64)

    with pytest.raises(ValueError, match="size limit"):
        http_limits.read_bounded(_Response(), limit=16)


def test_read_error_detail_is_bounded() -> None:
    class _Error:
        def read(self, size=-1):
            return b"e" * (size if size and size > 0 else 4096)

    detail = http_limits.read_error_detail(_Error(), limit=8)
    assert len(detail) == 8
