"""管理端 JWT 工具审批决策端点：租户隔离 + ticket_id 定位 + 错误映射。

对应 features 056/061 的浏览器侧决策入口（approval_todos.decide_admin_approval_todo）。
与内部 /gatekeeper/decide（service token + 票据原文）互补：这里只有票据 ID。
"""
from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException

from app.api.routes import approval_todos


class _Outcome:
    ticket_id = "tk-decided"
    state = type("S", (), {"value": "approved"})()
    revision = 2


class _FakeCollection:
    def __init__(self, doc):
        self._doc = doc

    async def find_one(self, query):
        self.last_query = query
        return self._doc


class _FakeDB(dict):
    pass


def _stub(monkeypatch, doc, decide_impl=None):
    """替换 DB 与 kernel，记录定位 query 和 decide 参数。"""
    from app.common import approval_kernel as kernel_module
    from app.core import db as db_module

    seen: dict = {}
    collection = _FakeCollection(doc)
    db = _FakeDB()
    db["approval_tickets"] = collection
    monkeypatch.setattr(db_module, "get_db", lambda: db, raising=False)

    class _FakeKernel:
        def __init__(self, db, audit_db):
            seen["db"] = db

        async def decide(self, **kwargs):
            seen["decide_kwargs"] = kwargs
            if decide_impl:
                return decide_impl(**kwargs)
            return _Outcome()

    monkeypatch.setattr(kernel_module, "ApprovalKernel", _FakeKernel)
    return seen, collection


def _call(*, ticket_id, approved, tenant_id, user_id, reason=""):
    return asyncio.run(approval_todos.decide_admin_approval_todo(
        ticket_id=ticket_id,
        payload=approval_todos.AdminApprovalDecision(approved=approved, reason=reason),
        current_user={"tenant_id": tenant_id, "user_id": user_id},
    ))


def test_cross_tenant_ticket_is_not_found(monkeypatch) -> None:
    """其它租户票据返回统一 404，不泄漏存在性。"""
    _stub(monkeypatch, None)
    with pytest.raises(HTTPException) as exc:
        _call(ticket_id="tk-x", approved=True, tenant_id="own", user_id="admin-1")
    assert exc.value.status_code == 404
    assert exc.value.detail == "approval_ticket_not_found"


def test_decide_uses_ticket_id_and_tenant_locator(monkeypatch) -> None:
    doc = {
        "ticket_id": "tk-1", "source": "tool", "source_id": "gate-abc",
        "tenant_id": "own", "actor_id": "requester-1",
    }
    seen, collection = _stub(monkeypatch, doc)
    result = _call(ticket_id="tk-1", approved=True, tenant_id="own", user_id="admin-1")

    assert result["code"] == 0
    assert result["data"]["ticketId"] == "tk-decided"
    assert collection.last_query == {"ticket_id": "tk-1", "tenant_id": "own"}
    kw = seen["decide_kwargs"]
    assert kw["ticket_id"] == "tk-1"
    assert kw["tenant_id"] == "own"
    assert kw["actor_id"] == "admin-1"
    assert kw["approved"] is True
    assert "token" not in kw  # 浏览器侧无票据原文，端点不传 token


def test_kernel_error_maps_to_409(monkeypatch) -> None:
    """kernel 自批/冲突等 ApprovalError 映射为 409，不泄漏内部细节。"""
    from app.common.approval_kernel import ApprovalError

    doc = {"ticket_id": "tk-2", "source": "tool", "tenant_id": "own"}

    def boom(**kwargs):
        raise ApprovalError("self approval forbidden", code="self_approval", source_id="tk-2")

    _stub(monkeypatch, doc, decide_impl=boom)
    with pytest.raises(HTTPException) as exc:
        _call(ticket_id="tk-2", approved=True, tenant_id="own", user_id="requester")
    assert exc.value.status_code == 409
    assert exc.value.detail == "approval_kernel_self_approval"
