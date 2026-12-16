from __future__ import annotations

import asyncio
import io
import urllib.request

import httpx
import pytest
from fastapi import HTTPException

from app.api.routes import offline_packages, skill_canary
from app.services import outbound_url
from app.services.outbound_url import _NoRedirectHandler, _PublicRedirectHandler, OutboundURLBlocked


def _req(url: str) -> urllib.request.Request:
    return urllib.request.Request(url, data=b"{}", method="POST")


def test_public_redirect_handler_blocks_private_target(monkeypatch) -> None:
    monkeypatch.delenv("MOGO_ALLOW_PRIVATE_OUTBOUND", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    handler = _PublicRedirectHandler()
    with pytest.raises(OutboundURLBlocked):
        handler.redirect_request(_req("https://example.com/a"), None, 302, "Found", {}, "http://127.0.0.1/admin")


def test_no_redirect_handler_refuses_redirects() -> None:
    with pytest.raises(OutboundURLBlocked):
        _NoRedirectHandler().redirect_request(_req("http://10.0.0.1/a"), None, 302, "Found", {}, "http://10.0.0.1/b")


def test_skill_canary_requires_skill_in_actor_tenant() -> None:
    class _Skills:
        called = False

        async def find_one(self, flt, projection=None):
            _Skills.called = True
            return {"_id": "sk1"} if flt.get("tenant_id") == "t1" else None

    class _Db:
        skills = _Skills()

    asyncio.run(skill_canary._require_skill_access(_Db(), "sk1", {"service": False, "tenant_id": "t1"}))
    with pytest.raises(HTTPException) as error:
        asyncio.run(skill_canary._require_skill_access(_Db(), "sk1", {"service": False, "tenant_id": "t2"}))
    assert error.value.status_code == 404
    asyncio.run(skill_canary._require_skill_access(_Db(), "sk1", {"service": True, "tenant_id": ""}))


def test_offline_package_json_read_is_bounded(monkeypatch) -> None:
    class _Response:
        def __init__(self, body: bytes):
            self._body = body

        def raise_for_status(self) -> None:
            pass

        def read(self, limit=None) -> bytes:
            if limit is None:
                return self._body
            return self._body[:limit]

    class _Client:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def stream(self, *args, **kwargs):
            response = _Response(b"{" + b" " * (9 * 1024 * 1024) + b"}")

            class _Ctx:
                def __enter__(self_inner):
                    return response

                def __exit__(self_inner, *args):
                    return False

            return _Ctx()

    monkeypatch.setattr(offline_packages.httpx, "Client", _Client)
    monkeypatch.setenv("MOGO_SANDBOX_MANAGER_URL", "http://sandbox-manager")
    monkeypatch.setenv("MOGO_SANDBOX_MANAGER_TOKEN", "token")
    with pytest.raises(HTTPException) as error:
        offline_packages._json("GET", "")
    assert error.value.status_code == 503


def test_offline_package_async_read_is_bounded() -> None:
    class _AsyncResponse:
        async def aiter_bytes(self):
            yield b"a" * (2 * 1024 * 1024 + 1)

    with pytest.raises(ValueError):
        asyncio.run(offline_packages._read_bounded_async(_AsyncResponse()))
