"""Regression tests for the governance permission self-check endpoint."""

from __future__ import annotations

import pytest

from app.api.routes import governance


@pytest.mark.asyncio
async def test_check_permission_uses_effective_codes(monkeypatch) -> None:
    seen: dict = {}

    async def _codes(self, ctx):
        seen["ctx"] = ctx
        return {"knowledge:read"}

    monkeypatch.setattr(governance.RbacLayer, "_effective_codes", _codes)

    result = await governance.check_permission(
        code="knowledge:read",
        actor={"user_id": "u1", "tenant_id": "t1", "role_ids": ["role-a"]},
    )

    assert result == {"code": "knowledge:read", "satisfied": True}
    ctx = seen["ctx"]
    assert ctx.tool == "governance.permission.check"
    assert ctx.tenant_id == "t1"
    assert ctx.user_id == "u1"
    assert ctx.roles == ["role-a"]
    assert ctx.annotations == {"required_code": "knowledge:read"}


@pytest.mark.asyncio
async def test_check_permission_falls_back_to_admin_role(monkeypatch) -> None:
    seen: dict = {}

    async def _codes(self, ctx):
        seen["ctx"] = ctx
        return set()

    monkeypatch.setattr(governance.RbacLayer, "_effective_codes", _codes)

    result = await governance.check_permission(
        code="knowledge:read",
        actor={"user_id": "admin", "tenant_id": "t1"},
    )

    assert result == {"code": "knowledge:read", "satisfied": False}
    assert seen["ctx"].roles == ["system:t1:full_access_admin"]
