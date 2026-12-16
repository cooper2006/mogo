from __future__ import annotations

import asyncio
import inspect

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.api.routes import auth, directory, dsh_plugins, sandbox_settings, tools
from app.api.routes.system_audit import audit_logs
from app.api.operations_access import get_system_operator


def _request(ip: str = "203.0.113.9", headers: list[tuple[bytes, bytes]] | None = None) -> Request:
    return Request({
        "type": "http", "method": "POST", "path": "/", "query_string": b"",
        "headers": headers or [], "client": (ip, 1234),
    })


class _DenyLimiter:
    def check(self, key: str) -> bool:
        return False

    def record_failure(self, key: str) -> None:
        raise AssertionError("denied requests must not record")

    def record_success(self, key: str) -> None:
        pass


class _Result:
    def __init__(self, matched_count: int) -> None:
        self.matched_count = matched_count


class _InviteCol:
    def __init__(self, matched_count: int) -> None:
        self.matched_count = matched_count
        self.filters: list[dict] = []

    async def update_one(self, flt, update):
        self.filters.append(flt)
        return _Result(self.matched_count)


class _Db:
    def __init__(self, col: _InviteCol) -> None:
        self.col = col

    def __getitem__(self, name: str):
        return self.col


def test_recovery_endpoints_rate_limited(monkeypatch) -> None:
    monkeypatch.setattr(auth, "get_default_limiter", lambda: _DenyLimiter())
    with pytest.raises(HTTPException) as error:
        asyncio.run(auth.request_recovery(auth.RecoveryRequest(username="u"), _request()))
    assert error.value.status_code == 429
    with pytest.raises(HTTPException) as error:
        asyncio.run(auth.reset_with_recovery(
            auth.RecoveryResetRequest(token="x" * 24, newPassword="StrongPass!12345"), _request()
        ))
    assert error.value.status_code == 429


def test_recovery_key_trusts_forwarded_only_from_loopback() -> None:
    assert auth._recovery_rate_limit_key(_request("198.51.100.7", [(b"x-real-ip", b"1.2.3.4")])) == "password_recovery:198.51.100.7"
    assert auth._recovery_rate_limit_key(_request("127.0.0.1", [(b"x-real-ip", b"1.2.3.4")])) == "password_recovery:1.2.3.4"


def test_change_password_revokes_all_sessions_and_refresh_tokens(monkeypatch) -> None:
    calls: list[tuple[str, dict]] = []

    class _Col:
        async def delete_many(self, query):
            calls.append((self.name, query))

    class _FakeDb:
        def __getitem__(self, name: str):
            col = _Col()
            col.name = name
            return col

    monkeypatch.setattr(auth, "get_db", lambda: _FakeDb())
    monkeypatch.setattr(auth, "_password_matches", lambda user, password: True)

    async def fake_set_password(*args, **kwargs):
        return None

    monkeypatch.setattr(auth, "set_account_password", fake_set_password)
    current_user = {"username": "alice", "tenant_id": "tenant-a", "password": "x"}
    result = asyncio.run(auth.change_my_password(
        auth.PasswordChangeRequest(currentPassword="old", newPassword="StrongPass!12345"),
        authorization=None,
        current_user=current_user,
    ))
    assert result == {"success": True}
    assert ("admin_sessions", {"tenant_id": "tenant-a", "username": "alice"}) in calls
    assert (auth.REFRESH_TOKEN_COLLECTION, {"tenant_id": "tenant-a", "username": "alice"}) in calls


def test_sandbox_settings_requires_system_operator() -> None:
    for path in ("/status", "/settings"):
        route = next(r for r in sandbox_settings.router.routes if getattr(r, "path", "") == path)
        deps = [d.call for d in route.dependant.dependencies]
        assert get_system_operator in deps


@pytest.mark.asyncio
async def test_verify_plugin_encodes_path_parameter(monkeypatch) -> None:
    captured: list[str] = []

    def fake_forward(method, path, tenant_id, body=None):
        captured.append(path)
        return {"ok": True}

    monkeypatch.setattr(dsh_plugins, "_forward", fake_forward)
    await dsh_plugins.verify_plugin("x%3FtenantId=evil", admin={"tenant_id": "tenant-a"})
    assert captured == ["/x%253FtenantId%3Devil/verify"]


@pytest.mark.asyncio
async def test_discover_tool_encodes_path_parameter(monkeypatch) -> None:
    captured: list[str] = []

    class _ToolsCol:
        async def find_one(self, *args, **kwargs):
            return {"_id": "x"}

    class _FakeDb:
        external_tools = _ToolsCol()

    monkeypatch.setattr(tools, "get_db", lambda: _FakeDb())

    def fake_request(method, path, tenant_id, payload=None, **kwargs):
        captured.append(path)
        return {"code": 0, "data": {}}

    monkeypatch.setattr(tools, "_request_backend", fake_request)
    await tools.discover_tool("x%3FtenantId=evil", current_user={"tenant_id": "tenant-a"})
    assert captured == ["/x%253FtenantId%3Devil/discover"]


def test_claim_invite_is_conditional_and_single_use() -> None:
    col = _InviteCol(1)
    asyncio.run(directory._claim_invite(_Db(col), {"_id": "inv1"}))
    assert col.filters == [{"_id": "inv1", "status": "active"}]

    col = _InviteCol(0)
    with pytest.raises(HTTPException) as error:
        asyncio.run(directory._claim_invite(_Db(col), {"_id": "inv1"}))
    assert error.value.status_code == 409


def test_audit_page_depth_is_capped() -> None:
    from app.api.routes import system_audit
    route = next(r for r in system_audit.router.routes if getattr(r, "path", "") == "/logs")
    param = next(p for p in route.dependant.query_params if p.name == "page")
    assert any(getattr(m, "le", None) == 200 for m in param.field_info.metadata)
