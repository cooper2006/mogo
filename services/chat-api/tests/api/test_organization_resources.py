"""Regression tests for the 045 P2 organization-resource endpoints.

Two defects motivated this file:

1. ``_parse_authorization`` called the **async** ``resolve_session_user``
   without ``await``, so it returned a coroutine object instead of the
   resolved session dict.  The next line did ``resolved.get("user", {})``
   and blew up with
   ``AttributeError: 'coroutine' object has no attribute 'get'`` — which
   surfaced to the browser as **500 Internal Server Error** on
   ``/organization-skills/catalog``, ``/organization-tools/catalog`` and
   ``/models/available-by-org``.

   It additionally passed the *bare* token (already stripped of the
   ``Bearer `` prefix) into ``resolve_session_user``, which extracts the
   Bearer prefix itself — so even with ``await`` added the lookup would
   have failed to find the token.

2. ``_parse_authorization`` swallowed ``HTTPException`` raised by the
   session layer and re-wrapped it as ``invalid_session: ...``.  The
   session layer already produces meaningful 401 details
   (``invalid_token`` / ``session_expired`` / ``session_not_found`` /
   ``user_not_found``); those must pass through unchanged so clients can
   distinguish "log in again" from "your session expired".
"""

from __future__ import annotations

import asyncio

import pytest

from app.api.endpoints import organization_resources as org_res


def _install_fake_resolver(
    monkeypatch,
    resolved: dict | None = None,
    error: Exception | None = None,
) -> list[str]:
    """Replace the session resolver and record the authorization headers seen."""
    seen: list[str] = []

    async def fake_resolve(authorization):
        seen.append(authorization)
        if error is not None:
            raise error
        return resolved if resolved is not None else {
            "session": {"_id": "s1", "tenant_id": "t1"},
            "user": {"_id": "u1", "tenant_id": "t1"},
            "tenant_id": "t1",
            "org_id": "",
        }

    monkeypatch.setattr(
        "app.services.end_user_session.resolve_session_user",
        fake_resolve,
    )
    return seen


def test_parse_authorization_awaits_async_resolver(monkeypatch) -> None:
    """The resolver is async — the result must be awaited, not returned raw."""
    seen = _install_fake_resolver(monkeypatch)

    resolved = asyncio.run(org_res._parse_authorization("Bearer tok"))

    assert resolved["user"]["_id"] == "u1"
    # The full header must be forwarded: ``resolve_session_user`` extracts the
    # ``Bearer `` prefix itself, so a bare token would not be found.
    assert seen == ["Bearer tok"]


def test_tenant_and_user_returns_user_and_tenant(monkeypatch) -> None:
    _install_fake_resolver(monkeypatch)

    user_id, tenant_id = asyncio.run(org_res._tenant_and_user("Bearer tok"))

    assert user_id == "u1"
    assert tenant_id == "t1"


@pytest.mark.parametrize(
    "authorization",
    [None, "", "tok-without-prefix"],
)
def test_parse_authorization_rejects_missing_bearer(authorization) -> None:
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(org_res._parse_authorization(authorization))
    assert excinfo.value.status_code == 401


def test_parse_authorization_passes_through_session_401(monkeypatch) -> None:
    """Session-layer 401 details must not be re-wrapped as ``invalid_session``."""
    from fastapi import HTTPException

    _install_fake_resolver(monkeypatch, error=HTTPException(status_code=401, detail="session_expired"))

    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(org_res._parse_authorization("Bearer tok"))

    assert excinfo.value.status_code == 401
    assert excinfo.value.detail == "session_expired"


def test_catalog_endpoints_reach_auth_without_500(monkeypatch) -> None:
    """Regression: the catalog endpoints must not 500 on the auth lookup."""
    from fastapi import HTTPException

    _install_fake_resolver(monkeypatch, error=HTTPException(status_code=401, detail="invalid_token"))

    async def fake_tools(*_args, **_kwargs):
        return []

    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(
            org_res.list_organization_tools_catalog(
                keyword="",
                page=1,
                pageSize=20,
                authorization="Bearer tok",
            )
        )

    # A rejected session must surface as 401, never as 500.
    assert excinfo.value.status_code == 401
