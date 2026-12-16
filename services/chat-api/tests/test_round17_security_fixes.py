"""Round 17: non-ASCII token comparison and active-tenant session checks."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.principal import _identity_tenant
from app.core.secure_compare import constant_time_equals
from app.services import end_user_session


def test_constant_time_equals_handles_non_ascii_values() -> None:
    assert constant_time_equals("密钥", "密钥") is True
    assert constant_time_equals("密钥", "密鈅") is False
    assert constant_time_equals("密钥", "expected-ascii") is False
    assert constant_time_equals("", "") is False


def test_identity_tenant_accepts_legacy_top_level_only_fixture() -> None:
    # Real resolution always carries session/user documents; this fixture
    # shape is used by older endpoint mocks.
    assert _identity_tenant({"tenant_id": "tenant-a"}) == "tenant-a"


def test_session_resolution_rejects_inactive_tenant(monkeypatch) -> None:
    now = datetime.now(tz=timezone.utc)
    session = {
        "_id": "session-1",
        "user_id": "a" * 32,
        "tenant_id": "tenant-disabled",
        "status": "active",
        "created_at": now,
        "expires_at": now + timedelta(hours=1),
    }

    class _Collection:
        async def find_one(self, _query):
            return dict(session)

    class _DB(dict):
        def __getitem__(self, name):
            return _Collection()

    async def _is_selectable(_db, _tenant_id):
        return False

    monkeypatch.setattr(end_user_session, "get_settings", lambda: SimpleNamespace(
        END_USER_AUTH_SECRET="test-secret", END_USER_AUTH_TOKEN_TTL_SECONDS=3600
    ))
    monkeypatch.setattr(end_user_session, "parse_and_verify_session_token", lambda *_a, **_k: "token-1")
    monkeypatch.setattr(end_user_session, "get_db", lambda: _DB())

    async def _timeout_ok(*_args, **_kwargs):
        return SimpleNamespace(ok=True)

    monkeypatch.setattr(end_user_session, "enforce_session_timeout", _timeout_ok)
    monkeypatch.setattr(end_user_session, "is_tenant_selectable", _is_selectable)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(end_user_session.resolve_session_user("Bearer token"))
    assert exc.value.status_code == 403
    assert exc.value.detail == "tenant_not_active"
