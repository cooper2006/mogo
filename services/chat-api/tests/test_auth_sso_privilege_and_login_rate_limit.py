from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.endpoints import auth as auth_module
from app.services import end_user_tenant_access as access_module


TENANT_ID = "org_1"
ADMIN_ID = "a" * 32


class _Cursor:
    def __init__(self, rows):
        self.rows = rows

    async def to_list(self, length):
        return self.rows[:length]


class _Collection:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def find(self, query, projection=None):
        tenant_ids = set(query.get("tenant_id", {}).get("$in", []))
        status = query.get("status")
        return _Cursor([
            row for row in self.rows
            if (not tenant_ids or row.get("tenant_id") in tenant_ids)
            and (status is None or row.get("status") == status)
        ])

    async def find_one(self, query, projection=None):
        for row in self.rows:
            if all(row.get(key) == value for key, value in query.items()):
                return row
        return None


class _Db:
    def __init__(self, *, admin_accounts=None, organizations=None, tenants=None, users=None):
        self.admin_accounts = _Collection(admin_accounts)
        self.organizations = _Collection(organizations)
        self.tenants = _Collection(tenants)
        self.users = _Collection(users)
        self.system_bootstrap = _Collection([{"_id": "singleton", "completed": True}])

    def __getitem__(self, name):
        return {
            "tenants": self.tenants,
            "organizations": self.organizations,
            "admin_accounts": self.admin_accounts,
            "users": self.users,
            "end_users": self.users,
            "system_bootstrap": self.system_bootstrap,
        }[name]


def _admin_account(**overrides):
    row = {
        "_id": ADMIN_ID,
        "tenant_id": TENANT_ID,
        "username": "ops@corp.com",
        "email": "admin@corp.com",
        "status": "active",
        "group_code": "admin",
        "role_name": "admin",
        "org_name": "示例科技",
    }
    row.update(overrides)
    return row


def _run_admin_sso(monkeypatch, user, db):
    async def fake_resolve(authorization):
        return {"user": user}

    async def fake_candidates(db_arg, users):
        return [{"tenantId": TENANT_ID, "spaceType": "enterprise", "canAccessAdmin": True}]

    def fake_token(subject, secret, expires_in_seconds=None):
        return ("sso-ticket", 60, "session-id")

    monkeypatch.setattr(auth_module, "_resolve_session_user", fake_resolve)
    monkeypatch.setattr(auth_module, "_identity_tenant", lambda resolved: TENANT_ID)
    monkeypatch.setattr(auth_module, "load_tenant_candidates", fake_candidates)
    monkeypatch.setattr(auth_module, "get_db", lambda: db)
    monkeypatch.setattr(auth_module, "get_settings", lambda: SimpleNamespace(ASKAI_ADMIN_JWT_SECRET="test-secret"))
    monkeypatch.setattr(auth_module, "_create_admin_token", fake_token)
    return asyncio.run(auth_module.admin_sso("Bearer session"))


def test_admin_sso_rejects_unverified_self_registered_attacker(monkeypatch):
    # Even when the admin account's own email collides, an explicitly
    # unverified self-registered user must not receive an admin ticket.
    user = {
        "login_name": "ops@corp.com",
        "email": "ops@corp.com",
        "email_verified": False,
        "tenant_id": TENANT_ID,
    }
    db = _Db(admin_accounts=[_admin_account(email="ops@corp.com")])
    assert _run_admin_sso(monkeypatch, user, db).code != 0


def test_admin_sso_rejects_login_name_collision_without_email_binding(monkeypatch):
    # Legacy user has no email_verified field, but only its self-asserted
    # login_name matches the admin account; the bound email does not.
    user = {"login_name": "ops@corp.com", "email": "attacker@corp.com", "tenant_id": TENANT_ID}
    db = _Db(admin_accounts=[_admin_account()])
    assert _run_admin_sso(monkeypatch, user, db).code != 0


def test_admin_sso_allows_legacy_admin_by_email_binding(monkeypatch):
    # Provisioned end users predate email_verified; their admin account is
    # bound through the account's own email (case-insensitive).
    user = {"login_name": "admin", "email": "ADMIN@CORP.COM", "tenant_id": TENANT_ID}
    db = _Db(admin_accounts=[_admin_account()])
    response = _run_admin_sso(monkeypatch, user, db)
    assert response.code == 0
    assert response.data["sso_token"] == "sso-ticket"


def test_admin_sso_allows_explicit_admin_user_id_binding(monkeypatch):
    user = {
        "login_name": "someone",
        "email": "unrelated@corp.com",
        "admin_user_id": ADMIN_ID,
        "tenant_id": TENANT_ID,
    }
    db = _Db(admin_accounts=[_admin_account()])
    assert _run_admin_sso(monkeypatch, user, db).code == 0


def test_admin_sso_explicit_admin_user_id_does_not_fallback_to_email(monkeypatch):
    user = {
        "login_name": "admin",
        "email": "admin@corp.com",
        "admin_user_id": "b" * 32,
        "tenant_id": TENANT_ID,
    }
    db = _Db(admin_accounts=[_admin_account()])
    assert _run_admin_sso(monkeypatch, user, db).code != 0


def test_load_tenant_candidates_denies_login_name_collision():
    user = {"_id": "u1", "tenant_id": TENANT_ID, "login_name": "ops@corp.com", "email": "attacker@corp.com"}
    db = _Db(admin_accounts=[_admin_account()])
    candidates = asyncio.run(access_module.load_tenant_candidates(db, [user]))
    assert candidates[0]["canAccessAdmin"] is False


def test_load_tenant_candidates_grants_admin_by_email_binding():
    user = {"_id": "u1", "tenant_id": TENANT_ID, "login_name": "admin", "email": "admin@corp.com"}
    db = _Db(admin_accounts=[_admin_account()])
    candidates = asyncio.run(access_module.load_tenant_candidates(db, [user]))
    assert candidates[0]["canAccessAdmin"] is True


def test_load_tenant_candidates_denies_unverified_self_registered_user():
    user = {
        "_id": "u1",
        "tenant_id": TENANT_ID,
        "login_name": "admin",
        "email": "admin@corp.com",
        "email_verified": False,
    }
    db = _Db(admin_accounts=[_admin_account()])
    candidates = asyncio.run(access_module.load_tenant_candidates(db, [user]))
    assert candidates[0]["canAccessAdmin"] is False


def test_find_verified_users_skips_unverified_self_registered(monkeypatch):
    rows = [
        {
            "tenant_id": TENANT_ID,
            "login_name": "alice",
            "email": "alice@example.com",
            "status": "active",
            "email_verified": False,
            "password_hash": "h",
            "password_salt": "s",
        },
        {
            "tenant_id": TENANT_ID,
            "login_name": "alice",
            "email": "alice@example.com",
            "status": "active",
            "password_hash": "h",
            "password_salt": "s",
        },
    ]
    monkeypatch.setattr(auth_module, "get_db", lambda: _Db(users=rows))
    monkeypatch.setattr(auth_module, "verify_password", lambda password, digest, salt: True)
    matched = asyncio.run(auth_module._find_verified_users("alice", "pw", None))
    assert len(matched) == 1
    assert "email_verified" not in matched[0]


def test_login_rate_key_is_scoped_to_username(monkeypatch):
    captured = {}

    def guard(key, **kwargs):
        captured["key"] = key
        raise RuntimeError("stop-before-db")

    monkeypatch.setattr(auth_module, "_auth_rate_limit_guard", guard)
    request = SimpleNamespace(client=SimpleNamespace(host="203.0.113.10"), headers={})
    with pytest.raises(RuntimeError):
        asyncio.run(auth_module.login(auth_module.LoginRequest(username="Alice", password="x"), request))
    assert captured["key"] == "login:203.0.113.10:alice"


def test_login_success_does_not_clear_another_accounts_failures(monkeypatch):
    auth_module._auth_attempts.clear()
    request = SimpleNamespace(client=SimpleNamespace(host="198.51.100.7"), headers={})

    async def fake_find(*, username, password, preferred_tenant_id):
        if username == "attacker":
            return [{"tenant_id": TENANT_ID, "login_name": "attacker"}]
        return []

    async def fake_candidates(db_arg, users):
        return [{"tenantId": TENANT_ID, "spaceType": "enterprise", "canAccessAdmin": False}]

    async def fake_session(user_doc, candidates):
        return {"accessToken": "session"}

    reset_calls = []
    monkeypatch.setattr(auth_module, "get_db", lambda: _Db())
    monkeypatch.setattr(auth_module, "_find_verified_users", fake_find)
    monkeypatch.setattr(auth_module, "load_tenant_candidates", fake_candidates)
    monkeypatch.setattr(auth_module, "_create_session", fake_session)
    monkeypatch.setattr(auth_module, "_auth_rate_limit_reset", lambda key: reset_calls.append(key))

    for _ in range(auth_module._LOGIN_MAX_FAILURES):
        response = asyncio.run(auth_module.login(
            auth_module.LoginRequest(username="victim", password="wrong"), request
        ))
        assert response.code == 1

    attacker = asyncio.run(auth_module.login(
        auth_module.LoginRequest(username="attacker", password="correct"), request
    ))
    assert attacker.code == 0
    assert reset_calls == []

    with pytest.raises(HTTPException) as exc:
        asyncio.run(auth_module.login(
            auth_module.LoginRequest(username="victim", password="wrong"), request
        ))
    assert exc.value.status_code == 429
    auth_module._auth_attempts.clear()
