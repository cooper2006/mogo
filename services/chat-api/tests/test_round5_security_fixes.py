from __future__ import annotations

import asyncio
import json

import pytest
from fastapi import HTTPException

from app.api.endpoints import auth
from app.api.endpoints.documents import get_icon_svg
from app.services.presentation.chart_svg_renderer import _theme_palette, render_chart_svg
from app.utils import markdown_assets


def test_login_rate_limit_blocks_after_failures_and_resets():
    auth._auth_attempts.clear()
    key = "login:203.0.113.10"
    for _ in range(auth._LOGIN_MAX_FAILURES):
        auth._auth_rate_limit_guard(
            key,
            limit=auth._LOGIN_MAX_FAILURES,
            window=auth._LOGIN_RATE_WINDOW_SECONDS,
            message="blocked",
        )
        auth._auth_rate_limit_record(key, window=auth._LOGIN_RATE_WINDOW_SECONDS)
    with pytest.raises(HTTPException) as exc:
        auth._auth_rate_limit_guard(
            key,
            limit=auth._LOGIN_MAX_FAILURES,
            window=auth._LOGIN_RATE_WINDOW_SECONDS,
            message="blocked",
        )
    assert exc.value.status_code == 429
    auth._auth_rate_limit_reset(key)
    auth._auth_rate_limit_guard(
        key,
        limit=auth._LOGIN_MAX_FAILURES,
        window=auth._LOGIN_RATE_WINDOW_SECONDS,
        message="blocked",
    )
    auth._auth_attempts.clear()


def test_theme_palette_rejects_injected_colors():
    palette = _theme_palette({
        "accent_color": 'red"/><script>alert(1)</script>',
        "title_color": "#abc",
        "muted_color": "zzzzzz",
    })
    assert palette["series"][0] == "#2563eb"
    assert palette["text"] == "#abc"
    assert palette["muted_text"] == "#64748b"
    svg = render_chart_svg(
        chart_type="line",
        payload={"title": "t", "categories": ["a"], "series": [{"name": "s", "values": [1]}]},
        theme={"accent_color": 'red"/><img src=x onerror=alert(1)>'},
        width=320,
        height=200,
    )
    assert "onerror" not in svg


def test_mermaid_html_escapes_diagram():
    html = markdown_assets._mermaid_html('<img src="x" onerror="alert(1)">')
    assert "<img" not in html
    assert "&lt;img" in html
    assert 'onerror="' not in html


def test_json_for_script_escapes_html_breakout():
    payload = {"title": "</script><script>alert(1)</script>&"}
    rendered = markdown_assets._json_for_script(payload)
    assert "</script" not in rendered
    assert "<" not in rendered
    assert json.loads(rendered)["title"] == payload["title"]


def test_icon_svg_ignores_non_hex_color():
    response = asyncio.run(get_icon_svg("sparkles", color='red"/><script>alert(1)</script>'))
    body = response.body.decode("utf-8")
    assert "<script" not in body
    assert 'stroke="red"' not in body


def test_owned_resource_rejects_path_traversal():
    from app.enterprise_capabilities.artifacts import resource_result

    class _Uploader:
        def read_bytes(self, *_args, **_kwargs):
            raise AssertionError("must not read another owner's object")

    with pytest.raises(PermissionError):
        resource_result._owned_resource(
            {"object_path": "users/u1/../u2/secret.png"},
            user_id="u1",
            uploader=_Uploader(),
        )


def test_render_text_placeholder_removes_temp_file(monkeypatch):
    import os

    captured = {}

    class _Uploader:
        def upload_file_with_path(self, path, user_id):
            captured["path"] = path
            return "ignored", "uploaded/path.png"

        def sign_url(self, object_path):
            return f"http://example.test/{object_path}"

    url = markdown_assets._render_text_placeholder("mermaid", _Uploader(), "u1", "mermaid")
    assert url
    assert captured["path"]
    assert not os.path.exists(captured["path"])


def test_auth_client_ip_uses_last_forwarded_hop():
    from types import SimpleNamespace

    request = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"),
        headers={"x-forwarded-for": "203.0.113.7, 10.0.0.1"},
    )
    assert auth._auth_client_ip(request) == "10.0.0.1"
    request.headers["x-real-ip"] = "198.51.100.7"
    assert auth._auth_client_ip(request) == "198.51.100.7"


def test_docx_generation_does_not_read_storage_objects(monkeypatch):
    from pathlib import Path

    from app.services import outbound_url_policy
    from app.tools import docx as docx_tool
    from app.utils import oss_uploader

    def fail(*_args, **_kwargs):
        raise AssertionError("must not read server storage objects")

    monkeypatch.setattr(docx_tool, "AliyunOSSUploader", fail, raising=False)
    monkeypatch.setattr(oss_uploader, "AliyunOSSUploader", fail)

    def block(*_args, **_kwargs):
        raise outbound_url_policy.OutboundURLPolicyError("blocked")

    monkeypatch.setattr(outbound_url_policy, "request_with_outbound_policy_sync", block)
    path = Path(
        docx_tool.generate_docx_file(
            "![x](https://files.example.com/users/other/secret.png)",
            "test_docx_storage.docx",
        )
    )
    try:
        assert path.is_file()
    finally:
        path.unlink(missing_ok=True)
