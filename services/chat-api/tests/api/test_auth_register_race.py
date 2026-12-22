"""Regression: concurrent registration duplicating an email returns 409, not 500.

The register endpoint checks for an existing user before hashing the password
(PBKDF2 120000 rounds) and inserting. Two concurrent requests from different
IPs can both pass the check-then-act window; the (tenant_id, login_name) unique
index rejects the second insert. It must be caught and mapped to the same 409
as the pre-check, instead of surfacing as an unhandled 500.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from pymongo.errors import DuplicateKeyError

from app.api.endpoints import auth as auth_module


TENANT = "tenant-0001"
EMAIL = "race-user@example.com"
PASSWORD = 'Str0ng!Pass9xYz'  # >= 12 chars, >= 4 classes


class _InsertCollisionUsers:
    """Users collection where find_one reports no user but insert collides."""

    def __init__(self):
        self.insert_called = False

    async def find_one(self, filt, projection=None):
        return None

    async def insert_one(self, doc):
        self.insert_called = True
        raise DuplicateKeyError("E11000 duplicate key error: (tenant_id, login_name)")


class _SimpleColl:
    def __init__(self, doc):
        self._doc = doc

    async def find_one(self, filt, projection=None):
        return dict(self._doc) if self._doc else None


class _FakeDb:
    def __init__(self):
        self.users = _InsertCollisionUsers()

    def __getitem__(self, name):
        if name == "system_bootstrap":
            return _SimpleColl({"_id": "singleton", "completed": True})
        if name == "organizations":
            return _SimpleColl({"tenant_id": TENANT, "org_name": "Acme"})
        if name == auth_module.USER_COLLECTION:
            return self.users
        raise KeyError(name)


async def _noop_async(*args, **kwargs):
    return None


def test_register_duplicate_insert_returns_409(monkeypatch):
    db = _FakeDb()
    monkeypatch.setattr(auth_module, "get_db", lambda: db)
    monkeypatch.setattr(auth_module, "_auth_client_ip", lambda request: "203.0.113.9")
    monkeypatch.setattr(auth_module, "_auth_rate_limit_guard", lambda *a, **k: None)
    monkeypatch.setattr(auth_module, "_auth_rate_limit_record", lambda *a, **k: None)
    monkeypatch.setattr(auth_module, "resolve_tenant_id", lambda value: TENANT)
    monkeypatch.setattr(auth_module, "_is_valid_tenant_id", lambda value: True)
    async def _selectable(*a, **k):
        return True
    monkeypatch.setattr(auth_module, "is_tenant_selectable", _selectable)
    monkeypatch.setattr(auth_module, "resolve_space_type", lambda doc: "enterprise")
    monkeypatch.setattr(auth_module, "validate_password_policy", lambda pw: SimpleNamespace(is_rejected=False))
    monkeypatch.setattr(auth_module, "_resolve_primary_department", lambda tid, did: _noop_async())
    monkeypatch.setattr(auth_module, "_assign_user_primary_department", lambda *a, **k: _noop_async())
    async def _no_candidates(*a, **k):
        return []
    monkeypatch.setattr(auth_module, "load_tenant_candidates", _no_candidates)
    async def _no_session(*a, **k):
        return {"session_id": "should-not-reach"}
    monkeypatch.setattr(auth_module, "_create_session", _no_session)

    payload = auth_module.RegisterRequest(
        tenant_id=TENANT, email=EMAIL, password=PASSWORD, nickname="Race"
    )
    response = asyncio.run(auth_module.register(payload, SimpleNamespace()))

    assert response.code == 409
    assert db.users.insert_called is True