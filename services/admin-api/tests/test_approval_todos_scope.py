"""056 审批中心管理端待办：跨租户读隔离 + 统一开关口径。

参照 analytics._resolve_main_scope 的范式：显式请求的 tenantId 非空且不等于
当前登录管理员的租户时必须 403；同租户与空值沿用当前租户（200）。
"""
from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException

from app.api.routes import approval_todos


def _stub_kernel(monkeypatch):
    """替换内核与 DB 门面，记录实际查询所用的 tenant_id。"""
    from app.common import approval_kernel as kernel_module
    from app.core import db as db_module

    seen: dict = {}

    class _FakeTodo:
        ticket_id = "tk-1"
        source_type = "tool"
        source_id = "src-1"
        approver_id = "u-1"
        deadline = None
        state = "pending"
        run_id = "run-1"
        node_id = "node-1"

    class _FakeKernel:
        def __init__(self, db, audit_db):
            seen["db"] = db

        async def list_todos(self, *, tenant_id, approver_id, status):
            seen["tenant_id"] = tenant_id
            seen["approver_id"] = approver_id
            seen["status"] = status
            return [_FakeTodo()]

    monkeypatch.setattr(kernel_module, "ApprovalKernel", _FakeKernel)
    monkeypatch.setattr(db_module, "get_db", lambda: object(), raising=False)
    return seen


def _call(*, tenant_id: str, current_user: dict):
    return asyncio.run(approval_todos.list_admin_approval_todos(
        current_user=current_user, tenantId=tenant_id, approver="", status="pending",
    ))


def test_cross_tenant_request_is_forbidden(monkeypatch) -> None:
    _stub_kernel(monkeypatch)
    with pytest.raises(HTTPException) as exc:
        _call(tenant_id="other-tenant", current_user={"tenant_id": "own-tenant"})
    assert exc.value.status_code == 403
    assert exc.value.detail == "无权限查看其他企业数据"


@pytest.mark.parametrize("requested", ["own-tenant", "", "   "])
def test_same_or_empty_tenant_returns_200(monkeypatch, requested: str) -> None:
    seen = _stub_kernel(monkeypatch)
    result = _call(tenant_id=requested, current_user={"tenant_id": "own-tenant"})
    assert result["code"] == 0
    assert seen["tenant_id"] == "own-tenant"


def test_kernel_enabled_reads_unified_flag(monkeypatch) -> None:
    _stub_kernel(monkeypatch)
    monkeypatch.delenv("APPROVAL_KERNEL_ENABLED", raising=False)
    monkeypatch.setenv("MOGO_FLAG_APPROVAL_KERNEL_ENABLED", "true")
    result = _call(tenant_id="", current_user={"tenant_id": "own-tenant"})
    assert result["data"]["kernelEnabled"] is True
