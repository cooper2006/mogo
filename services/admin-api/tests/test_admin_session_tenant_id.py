"""回归：登录/MFA 成功后写入的 admin_sessions 必须带 tenant_id。

历史 bug：``_issue_login_response`` 调 ``create_session()`` 漏传 tenant_id，
``_issue_mfa_login_response`` 用位置参数把 tenant_id 传到了 token_expires_at；
两处都导致 ``list_sessions_for_user()`` 按 tenant_id 查不到会话，
管理端「在线会话」列表永远为空。

只验证参数契约，不启动真实数据库。
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from app.api.routes import auth as auth_routes


@pytest.fixture
def captured_session(monkeypatch) -> dict:
    calls: list[dict] = []

    async def fake_create_session(**kwargs) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(auth_routes, "create_session", fake_create_session)
    # 本测试只验证参数契约，不触真实数据库：`_issue_login_response` 内
    # `mfa_gate.evaluate_login_gate(get_db(), ...)` 会把真实 get_db() 当参数
    # 传入（即便闸门已 mock 成放行，get_db() 仍会先求值）。本地无数据后端
    # 配置时 get_db() 回退 Mongo 空 URI 即抛 ConfigurationError——把 get_db
    # 也 mock 掉，使测试与数据后端解耦（colima/panweidb 生产下本就可用）。
    monkeypatch.setattr(auth_routes, "get_db", lambda: object())
    return calls


def test_password_login_writes_tenant_id(captured_session) -> None:
    """密码登录路径：create_session 必须收到 tenant_id。"""
    user = {
        "username": "admin",
        "tenant_id": "org-001",
        "password_hash": "hash",
        "password_salt": "salt",
        "status": "active",
    }
    auth_routes._profile_from_user = lambda user, tenant_id: {
        "name": "admin",
        "roleName": "租户管理员",
        "orgName": "测试租户",
        "username": "admin",
        "email": "",
        "phone": "",
        "tenantId": tenant_id,
    }
    # MFA 闸门默认放行；refresh token 签发走空实现，避免触库。
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(auth_routes.mfa_gate, "evaluate_login_gate", AsyncMock(return_value=type("G", (), {"action": "allow"})()))
    monkeypatch.setattr(auth_routes, "touch_account_last_login", AsyncMock())
    monkeypatch.setattr(auth_routes, "_assert_password_change_not_required", AsyncMock())
    monkeypatch.setattr(auth_routes, "_issue_refresh_token_pair", AsyncMock(return_value=None))
    try:
        from starlette.requests import Request

        request = Request({"type": "http", "method": "POST", "path": "/", "headers": [], "client": ("127.0.0.1", 1234)})
        asyncio.run(auth_routes._issue_login_response(user, "org-001", request))
    finally:
        monkeypatch.undo()

    assert len(captured_session) == 1, captured_session
    assert captured_session[0]["tenant_id"] == "org-001"
    assert captured_session[0]["username"] == "admin"
    assert isinstance(captured_session[0]["token_expires_at"], int)


def test_mfa_login_writes_tenant_id(captured_session, monkeypatch) -> None:
    """MFA 路径：tenant_id 不能再错位传给 token_expires_at。"""
    monkeypatch.setattr(auth_routes, "_issue_refresh_token_pair", AsyncMock(return_value=None))
    user_doc = {"username": "admin", "display_name": "管理员", "role_name": "租户管理员"}

    token, expires_at, sid, _ = asyncio.run(
        auth_routes._issue_mfa_login_response(
            None, user_doc, "org-001", "sess-001"
        )
    )

    assert token and expires_at and sid
    assert len(captured_session) == 1, captured_session
    assert captured_session[0]["session_id"] == sid
    assert captured_session[0]["tenant_id"] == "org-001"
    assert captured_session[0]["token_expires_at"] == expires_at
