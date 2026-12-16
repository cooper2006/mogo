"""Round 17: token/session lifecycle hardening and non-ASCII auth headers."""

from __future__ import annotations

import asyncio
import base64
import json

import pytest
from fastapi import HTTPException

from app.api import deps
from app.api.routes import capability_assets
from app.core.config import settings
from app.core.security import create_access_token


def test_service_check_rejects_non_ascii_token_without_raising(monkeypatch) -> None:
    monkeypatch.setattr(settings, "backend_service_token", "expected-ascii-token")
    with pytest.raises(HTTPException) as exc:
        capability_assets._require_service("密钥")
    assert exc.value.status_code == 401


def test_tenant_activation_check_fails_closed(monkeypatch) -> None:
    class _Collection:
        def __init__(self, row):
            self.row = row

        async def find_one(self, _query, _projection=None):
            return self.row

    class _DB:
        def __init__(self, row):
            self.row = row

        def __getitem__(self, _name):
            return _Collection(self.row)

    monkeypatch.setattr(deps.core_db, "get_db", lambda: _DB({"status": "disabled"}))
    assert asyncio.run(deps._tenant_is_active("tenant-1")) is False
    monkeypatch.setattr(deps.core_db, "get_db", lambda: _DB({"status": "active"}))
    assert asyncio.run(deps._tenant_is_active("tenant-1")) is True
    monkeypatch.setattr(deps.core_db, "get_db", lambda: _DB(None))
    assert asyncio.run(deps._tenant_is_active("tenant-1")) is True


def test_create_access_token_reuses_supplied_session_id(monkeypatch) -> None:
    monkeypatch.setattr(settings, "jwt_secret", "unit-test-secret")
    token, _expires, returned = create_access_token(
        {"username": "admin", "tenant_id": "tenant-1"},
        expires_in_seconds=60,
        session_id="existing-session",
    )
    assert returned == "existing-session"
    payload = json.loads(
        base64.urlsafe_b64decode(token.split(".", 1)[0] + "==").decode("utf-8")
    )
    assert payload["sub"]["session_id"] == "existing-session"
