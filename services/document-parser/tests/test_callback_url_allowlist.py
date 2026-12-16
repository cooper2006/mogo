"""Regression tests for the document-parser callback URL allowlist."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.domain.jobs import (
    _CALLBACK_BASE_URLS_ENV,
    CallbackRef,
    validate_callback_url,
)

ADMIN_CALLBACK = (
    "http://admin-api:8100/api/v1/knowledge/documents/doc-1/parse-callback"
    "?attempt=1"
)
CHAT_CALLBACK = (
    "http://chat-api:8000/api/v1/chat/file-previews/file-1/callback"
    "?attempt=1"
)


class _Body(BaseModel):
    callback: CallbackRef


def _app() -> FastAPI:
    app = FastAPI()

    @app.post("/jobs")
    def create(body: _Body):
        return {"url": body.callback.url}

    return app


def test_allowlisted_admin_and_chat_callbacks_pass():
    assert validate_callback_url(ADMIN_CALLBACK) is None
    assert validate_callback_url(CHAT_CALLBACK) is None
    assert CallbackRef(url=ADMIN_CALLBACK, token="t").url == ADMIN_CALLBACK
    assert CallbackRef(url=CHAT_CALLBACK, token="t").url == CHAT_CALLBACK


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest/meta-data/iam/security-credentials/",
        "http://evil.example.com/api/v1/knowledge/documents/doc-1/parse-callback",
        "http://user:pass@evil.example.com/api/v1/knowledge/documents/doc-1/parse-callback",
        "http://admin-api:8100/api/v1/knowledge/documents/../other/parse-callback",
        "http://admin-api:8100/api/v1/knowledge/documents/%2e%2e/parse-callback",
        "http://admin-api:8100/api/v1/knowledge/documents/doc-1/parse-callback#frag",
        "http://admin-api:8100/api/v2/knowledge/documents/doc-1/parse-callback",
        "ftp://admin-api:8100/api/v1/knowledge/documents/doc-1/parse-callback",
        "http://admin-api:9999/api/v1/knowledge/documents/doc-1/parse-callback",
        "not-a-url",
    ],
)
def test_disallowed_callback_urls_raise_value_error(url: str):
    with pytest.raises(ValueError):
        validate_callback_url(url)


def test_model_raises_http_400_for_ssrf_url():
    with pytest.raises(HTTPException) as exc:
        CallbackRef(
            url="http://169.254.169.254/latest/meta-data/", token="t",
        )
    assert exc.value.status_code == 400


def test_api_accepts_allowlisted_url_and_rejects_ssrf_with_400():
    client = TestClient(_app())
    good = client.post("/jobs", json={"callback": {"url": ADMIN_CALLBACK, "token": "t"}})
    assert good.status_code == 200
    assert good.json()["url"] == ADMIN_CALLBACK
    bad = client.post(
        "/jobs",
        json={
            "callback": {
                "url": "http://169.254.169.254/latest/meta-data/",
                "token": "t",
            }
        },
    )
    assert bad.status_code == 400


def test_custom_allowlist_overrides_defaults(monkeypatch):
    monkeypatch.setenv(_CALLBACK_BASE_URLS_ENV, "http://custom-admin:9999, http://custom-chat:8888")
    custom = "http://custom-admin:9999/api/v1/knowledge/documents/doc-1/parse-callback"
    assert validate_callback_url(custom) is None
    with pytest.raises(ValueError):
        validate_callback_url(ADMIN_CALLBACK)


def test_empty_allowlist_env_falls_back_to_defaults(monkeypatch):
    monkeypatch.setenv(_CALLBACK_BASE_URLS_ENV, "")
    assert validate_callback_url(ADMIN_CALLBACK) is None


def test_callback_client_rejects_disallowed_url_before_sending_bearer():
    from app.integrations.callbacks.admin_api_client import post_callback

    with pytest.raises(ValueError):
        post_callback("http://169.254.169.254/latest/meta-data/", "t", {})