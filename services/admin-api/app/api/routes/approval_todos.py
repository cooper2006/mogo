"""056 US1 — 统一审批待办端点（跨 tool/portal/sop 三来源）。

迁移期只读聚合视图：读取 ``ApprovalKernel.list_todos()`` 的 ``approval_tickets``
影子票据（由 R-7 旁路双写产生，开关 ``APPROVAL_KERNEL_ENABLED`` 控制）。

**边界说明**：本端点只做「统一视图 + 对账」，**不改变任何决策语义**。
三套旧状态机仍是唯一仲裁源；影子票据带 ``shadow=True`` 且不可被
``Kernel.decide`` 消费。开关关闭时（默认）集合为空，返回空列表而非报错——
这是灰度期的预期状态。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from pydantic import BaseModel

from app.common.approval_mirror import approval_kernel_enabled
from app.security import gatekeeper as gk
from app.security.service_token import ServiceTokenHeader

from .gatekeeper_internal import _require_service

router = APIRouter()

from app.api.deps import get_current_admin_user
from fastapi import Depends


@router.get("/todos")
async def list_unified_approval_todos(
    tenantId: str = Query(default="", description="租户过滤"),
    approver: str = Query(default="", description="审批人过滤"),
    status: str = Query(default="pending", pattern="^(pending|all)$"),
    service_token: ServiceTokenHeader = "",
) -> dict[str, Any]:
    """返回三类来源的统一待办；每条带 ``source_type`` / ``source_id`` 等统一字段。"""
    _require_service(
        service_token,
        tenant_id=str(tenantId or ""),
        scope=gk.SCOPE_GATEKEEPER_LIST_APPROVALS,
    )

    from app.common.approval_kernel import ApprovalKernel
    from app.core.db import get_db

    kernel = ApprovalKernel(db=get_db(), audit_db=get_db())
    todos = await kernel.list_todos(
        tenant_id=str(tenantId or ""),
        approver_id=str(approver or ""),
        status=status,  # type: ignore[arg-type]
    )
    return {
        "code": 0,
        "message": "success",
        "data": {
            "items": [
                {
                    "ticketId": t.ticket_id,
                    "sourceType": t.source_type,
                    "sourceId": t.source_id,
                    "approverId": t.approver_id,
                    "deadline": t.deadline.isoformat() if hasattr(t.deadline, "isoformat") else str(t.deadline or ""),
                    "state": t.state,
                    "runId": t.run_id,
                    "nodeId": t.node_id,
                }
                for t in todos
            ],
            "total": len(todos),
            # 诚实标注数据源状态，避免前端把空列表误读为「无待办」。
            "shadowOnly": True,
            "kernelEnabled": approval_kernel_enabled(),
        },
    }


@router.get("/todos/admin")
async def list_admin_approval_todos(
    current_user: dict = Depends(get_current_admin_user),
    tenantId: str = Query(default="", description="租户过滤"),
    approver: str = Query(default="", description="审批人过滤"),
    status: str = Query(default="pending", pattern="^(pending|all)$"),
) -> dict[str, Any]:
    """面向管理端浏览器的统一审批待办列表（使用管理员 JWT，而非内部 service token）。

    复用 ``ApprovalKernel.list_todos`` 的统一视图；返回结构与前缀 ``/todos`` 的内部端点一致，
    便于前端统一渲染。开关 ``APPROVAL_KERNEL_ENABLED`` 关闭（默认）时仍返回空列表（灰度期预期）。

    tenantId 未显式传入时回落当前管理员所属租户——查询按 ``{"tenant_id": <值>}``
    精确过滤，空串永远匹配不到任何票据（2026-11-19 修复：管理端统一待办恒空）。
    """
    from app.common.approval_kernel import ApprovalKernel
    from app.core.db import get_db

    # 租户隔离：管理端只能查看当前登录管理员所属企业的数据。
    # 参照 analytics._resolve_main_scope（analytics.py:63-71）的范式：
    # 显式请求的 tenantId 非空且不等于当前租户一律 403；空值回落当前租户。
    own_tenant_id = str(current_user.get("tenant_id") or "default")
    requested_tenant_id = str(tenantId or "").strip()
    if requested_tenant_id and requested_tenant_id != own_tenant_id:
        raise HTTPException(status_code=403, detail="无权限查看其他企业数据")
    tenant_id = requested_tenant_id or own_tenant_id
    kernel = ApprovalKernel(db=get_db(), audit_db=get_db())
    todos = await kernel.list_todos(
        tenant_id=tenant_id,
        approver_id=str(approver or ""),
        status=status,  # type: ignore[arg-type]
    )
    return {
        "code": 0,
        "message": "success",
        "data": {
            "items": [
                {
                    "ticketId": t.ticket_id,
                    "sourceType": t.source_type,
                    "sourceId": t.source_id,
                    "approverId": t.approver_id,
                    "deadline": t.deadline.isoformat()
                    if hasattr(t.deadline, "isoformat")
                    else str(t.deadline or ""),
                    "state": t.state,
                    "runId": t.run_id,
                    "nodeId": t.node_id,
                }
                for t in todos
            ],
            "total": len(todos),
            "shadowOnly": True,
            "kernelEnabled": approval_kernel_enabled(),
        },
    }


class AdminApprovalDecision(BaseModel):
    approved: bool
    reason: str = ""


@router.post("/todos/{ticket_id}/decide")
async def decide_admin_approval_todo(
    ticket_id: str,
    payload: AdminApprovalDecision,
    current_user: dict = Depends(get_current_admin_user),
) -> dict[str, Any]:
    """管理端 JWT 审批决策（056 R-1 / 061 OQ1=A）。

    与内部 ``/gatekeeper/decide``（service token + 一次性票据原文）互补：浏览器
    侧只有票据 ID，故走 ``ApprovalKernel.decide(ticket_id=...)`` 定位分支。
    审计、会签、revision 原子推进、no-self-approval 全部复用 kernel 既有逻辑。
    租户隔离在这里强制：只能决策当前管理员所属租户的票据。
    """
    from app.common.approval_kernel import (
        ApprovalError,
        ApprovalKernel,
        ApprovalSource,
    )
    from app.core.db import get_db

    tenant_id = str(current_user.get("tenant_id") or "default")
    actor_id = str(current_user.get("username") or current_user.get("user_id") or current_user.get("id") or "")
    db = get_db()
    doc = await db["approval_tickets"].find_one(
        {"ticket_id": str(ticket_id), "tenant_id": tenant_id}
    )
    if doc is None:
        # 越权或不存在：统一 404，不泄漏其它租户票据是否存在。
        raise HTTPException(status_code=404, detail="approval_ticket_not_found")
    source_raw = str(doc.get("source") or ApprovalSource.TOOL.value)
    try:
        source = ApprovalSource(source_raw)
    except ValueError:
        source = ApprovalSource.TOOL

    # 友好预检：票据已过期时给出明确原因，而不是让内核抛 conflict 后前端只看到
    # 机器码 `approval_kernel_approval.conflict`（061 闭环体验修复）。
    # Mongo 驱动把 ISODate 解成 naive UTC，比较前需补 tzinfo。
    from datetime import timezone as _timezone

    from app.common.shared_constants import utc_now as _utc_now

    _deadline = doc.get("deadline")
    if _deadline is not None:
        if getattr(_deadline, "tzinfo", None) is None:
            _deadline = _deadline.replace(tzinfo=_timezone.utc)
        if _deadline < _utc_now():
            raise HTTPException(
                status_code=409,
                detail="审批票据已过期（审批时间窗已结束），请重新发起该操作以生成新票据后再审批。",
            )

    try:
        outcome = await ApprovalKernel(db=db, audit_db=db).decide(
            source=source,
            source_id=str(doc.get("source_id") or ""),
            tenant_id=tenant_id,
            ticket_id=str(ticket_id),
            actor_id=actor_id,
            approved=bool(payload.approved),
            reason=str(payload.reason or ""),
        )
    except ApprovalError as exc:
        # detail 必须是字符串：前端直接把 detail 渲染给用户，对象会变成
        # [object Object]（同 409 老坑）。这里把稳定错误码翻成中文。
        _zh = {
            "approval.conflict": "票据状态已变更（可能已被他人处理），请刷新列表后重试。",
            "approval.not_found": "票据已不在待审批状态，请刷新列表。",
            "approval.actor_mismatch": "你无权审批该票据（审批人不匹配）。",
            "self_approval": "不能审批自己发起的票据。",
            "approval.self_approval": "不能审批自己发起的票据。",
        }.get(str(exc.code), "")
        raise HTTPException(
            status_code=409,
            detail=_zh or f"审批失败：{exc}",
            headers={"X-Approval-Error-Code": str(exc.code)},
        ) from exc
    return {
        "code": 0,
        "message": "success",
        "data": {
            "ticketId": outcome.ticket_id,
            "state": outcome.state.value,
            "revision": outcome.revision,
        },
    }
