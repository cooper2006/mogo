"""DS-2 (2026-11-24): default 归一 fail-open at the end_user API boundary.

``core/tenant.py`` deliberately stays untouched (hundreds of callers + legacy
keyless rows depend on ``resolve_tenant_id("") == "default"``). The guard lives
at the identity boundary in ``app/api/principal.py`` instead: a session whose
tenant failed to resolve is rejected before any scope query can read the
unowned rows that ``tenant_scope_filter("default")`` matches.
"""
from __future__ import annotations

import asyncio
import json

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.api import principal as principal_module
from app.api.principal import ApiPrincipal, _identity_tenant, require_api_principal, require_end_user_principal
from app.core.tenant import tenant_scope_filter


def _request(query: str = "", body: dict | None = None) -> Request:
    consumed = False
    raw = json.dumps(body or {}).encode("utf-8")

    async def receive():
        nonlocal consumed
        if consumed:
            return {"type": "http.request", "body": b"", "more_body": False}
        consumed = True
        return {"type": "http.request", "body": raw, "more_body": False}

    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/resource",
            "query_string": query.encode("utf-8"),
            "headers": [(b"content-type", b"application/json")],
        },
        receive,
    )


def _matches(doc: dict, flt: dict) -> bool:
    """Minimal Mongo matcher for the ``$or``/``$exists`` default-tenant scope."""
    for key, value in flt.items():
        if key == "$or":
            if not any(_matches(doc, clause) for clause in value):
                return False
        elif isinstance(value, dict) and "$exists" in value:
            if (key in doc) != value["$exists"]:
                return False
        elif doc.get(key) != value:
            return False
    return True


# ---------------------------------------------------------------------------
# Pure identity guard — no I/O, so a rejection cannot leak keyless rows
# ---------------------------------------------------------------------------


def test_session_empty_user_org_a_is_rejected() -> None:
    """Identity resolution failed: authoritative user tenant must not fall back
    to ``default`` (DS-2). The top-level derived tenant is deliberately ignored.
    """
    resolved = {
        "session": {"tenant_id": "  "},
        "user": {"_id": "u", "tenant_id": "org-A"},
        "tenant_id": "default",  # derived from the empty session — not trusted
    }
    with pytest.raises(HTTPException) as exc:
        _identity_tenant(resolved)
    assert exc.value.status_code == 401
    assert exc.value.detail == "identity_tenant_mismatch"


def test_session_org_a_user_org_b_is_rejected() -> None:
    resolved = {
        "session": {"tenant_id": "org-A"},
        "user": {"_id": "u", "tenant_id": "org-B"},
        "tenant_id": "org-A",
    }
    with pytest.raises(HTTPException) as exc:
        _identity_tenant(resolved)
    assert exc.value.status_code == 401
    assert exc.value.detail == "identity_tenant_mismatch"


@pytest.mark.parametrize(
    ("resolved", "expected"),
    [
        ({"session": {"tenant_id": "default"}, "user": {"tenant_id": ""}}, "default"),
        ({"session": {"tenant_id": "default"}, "user": {"tenant_id": "default"}}, "default"),
        ({"session": {}, "user": {"_id": "u"}}, "default"),  # double-empty legacy
        ({"user": {"_id": "u"}}, "default"),  # fabricated fixture without a session
    ],
)
def test_explicit_default_and_double_empty_legacy_stay_default(resolved, expected) -> None:
    assert _identity_tenant(resolved) == expected


# ---------------------------------------------------------------------------
# End-to-end through both end_user dependencies
# ---------------------------------------------------------------------------


def test_end_user_principal_mismatch_rejects_before_scope_query(monkeypatch) -> None:
    """require_end_user_principal rejects with 401 and never reaches the scope
    assertion (which is where a DB read would happen).
    """

    async def fake_resolve(_authorization):
        return {
            "session": {"tenant_id": ""},
            "user": {"_id": "u", "tenant_id": "org-A"},
            "tenant_id": "default",
        }

    monkeypatch.setattr(principal_module, "resolve_session_user", fake_resolve)

    async def must_not_query_db(*args, **kwargs):
        raise AssertionError("identity mismatch must fail before any scope query")

    monkeypatch.setattr(principal_module, "_assert_end_user_scope", must_not_query_db)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(require_end_user_principal(_request(), "Bearer t"))
    assert exc.value.status_code == 401
    assert exc.value.detail == "identity_tenant_mismatch"


def test_api_principal_end_user_path_uses_same_guard(monkeypatch) -> None:
    """require_api_principal's end_user fallback (no service token) is guarded
    too — both :144 and :158 must go through _identity_tenant.
    """
    from app.security import gatekeeper as gk

    monkeypatch.setattr(
        principal_module,
        "get_settings",
        lambda: type("Settings", (), {"ADMIN_BACKEND_SERVICE_TOKEN": ""})(),
    )
    monkeypatch.setattr(gk, "verify_service_call", lambda *args, **kwargs: None)
    monkeypatch.setattr(principal_module, "_incoming_service_issuer", lambda: None)

    async def fake_resolve(_authorization):
        return {
            "session": {"tenant_id": ""},
            "user": {"_id": "u", "tenant_id": "org-A"},
            "tenant_id": "default",
        }

    monkeypatch.setattr(principal_module, "resolve_session_user", fake_resolve)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(require_api_principal(_request(), authorization="Bearer t", service_token=""))
    assert exc.value.status_code == 401
    assert exc.value.detail == "identity_tenant_mismatch"


def test_end_user_principal_legacy_double_empty_defaults(monkeypatch) -> None:
    async def fake_resolve(_authorization):
        return {"session": {}, "user": {"_id": "u"}}

    monkeypatch.setattr(principal_module, "resolve_session_user", fake_resolve)

    async def no_scope(*args, **kwargs):
        return None

    monkeypatch.setattr(principal_module, "_assert_end_user_scope", no_scope)
    principal = asyncio.run(require_end_user_principal(_request(), "Bearer t"))
    assert principal == ApiPrincipal(kind="end_user", tenant_id="default", user_id="u")


# ---------------------------------------------------------------------------
# Compatibility: default scope still reaches keyless historical rows
# ---------------------------------------------------------------------------


def test_default_scope_still_matches_keyless_historical_rows() -> None:
    """core/tenant.py is unchanged: ``default`` still matches rows that never
    carried a tenant key, so the compatibility promise survives the guard.
    """
    docs = [
        {"_id": "keyless", "title": "legacy"},
        {"_id": "empty", "tenant_id": ""},
        {"_id": "null", "tenant_id": None},
        {"_id": "owned", "tenant_id": "org-A"},
    ]
    scope = tenant_scope_filter("default")
    matched = {doc["_id"] for doc in docs if _matches(doc, scope)}
    assert matched == {"keyless", "empty", "null"}
