from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import get_current_admin_user
from app.api.time_utils import parse_utc_datetime
from app.core.db import get_db
from app.core.ids import is_valid_backend_id, to_backend_id
from app.core.report_capacity import report_slot
from app.product.authorization import scoped
from app.repositories.directory_repository import DEPARTMENT_COLLECTION, USER_COLLECTION, USER_ORG_REL_COLLECTION
from app.services.directory_scope import department_user_ids
from app.services.token_audit import call_tools, permissions, require, safe_text, visible_summary
from app.services.token_usage_analytics_helpers import load_user_request_texts
from app.services.token_usage_category import UsageCategory, category_filter, usage_category
from app.services.token_usage_chat_history import load_visible_turn

router = APIRouter()
# Pagination depth cap: an unbounded offset lets a client force deep slices
# and large in-memory aggregations on every request.
MAX_ANALYTICS_OFFSET = 10000

# 007 pricing table（058 T015 收敛为单一来源，见 app.common.shared_constants）。
from app.common.shared_constants import MODEL_PRICES, DEFAULT_PRICE


def _cost_usd(row: dict[str, Any]) -> float:
    """Single-row cost in USD, 6 decimals (035 T013).

    Prefers the instrumented ``cost_estimate_usd`` (written by chat-api's 007
    pricing) and falls back to MODEL_PRICES x token count for historical rows
    that predate the estimate — the same arithmetic the summary uses, so the
    drilldown and the total stay on one source.
    """
    model_name = str(row.get("model_name") or "").strip()
    in_price, out_price = MODEL_PRICES.get(model_name, DEFAULT_PRICE)
    try:
        estimate = float(row.get("cost_estimate_usd") or 0.0)
    except (TypeError, ValueError):
        estimate = 0.0
    if estimate > 0:
        return round(estimate, 6)
    prompt = int(row.get("prompt_tokens") or 0)
    completion = int(row.get("completion_tokens") or 0)
    return round((prompt * in_price + completion * out_price) / 1_000_000.0, 6)


def _escape_regex(text: str) -> dict[str, str]:
    return {"$regex": re.escape(text), "$options": "i"}


def _to_ms(value: Any) -> int:
    """start_time/end_time may be epoch int 或 BSON datetime；normalize to ms."""
    if value is None:
        return 0
    if isinstance(value, datetime):
        return int(value.timestamp() * 1000)
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _resolve_main_scope(current_user: dict[str, Any], requested_tenant_id: str) -> tuple[dict[str, Any], str]:
    own_tenant_id = str(current_user.get("tenant_id") or "default")
    request_tenant_id = str(requested_tenant_id or "").strip()

    # Token 统计固定按当前登录企业隔离，禁止跨企业读取。
    if request_tenant_id and request_tenant_id != own_tenant_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权限查看其他企业数据")

    return {"tenant_id": own_tenant_id}, own_tenant_id


def _summary_defaults() -> dict[str, Any]:
    return {
        "totalCalls": 0,
        "totalTokens": 0,
        "promptTokens": 0,
        "completionTokens": 0,
        "avgTokens": 0,
        "lastCalledAt": None,
        "last24hCalls": 0,
        "last24hTokens": 0,
        "activeUsers": 0,
        "activeDepartments": 0,
        "costsByCurrency": {"CNY": 0.0, "USD": 0.0},
        "pricedCallsByCurrency": {"CNY": 0, "USD": 0},
        "avgCostsByCurrency": {"CNY": 0.0, "USD": 0.0},
        "last24hCostsByCurrency": {"CNY": 0.0, "USD": 0.0},
        "unpricedCalls": 0,
        "totalCost": 0.0,
        "avgCost": 0.0,
        "last24hCost": 0.0,
    }


def _merge_legacy_cost_fields(summary: dict[str, Any]) -> dict[str, Any]:
    """mogo 前端仍展示 totalCost/avgCost/last24hCost（USD 口径的单一数值）。

    上游把成本拆成 ``*ByCurrency`` 分币种结构；这里按 USD 桶折算回 mogo 的三个
    标量字段，保证两套前端都能取到值。
    """
    merged = dict(summary)
    costs = merged.get("costsByCurrency") or {}
    avg_costs = merged.get("avgCostsByCurrency") or {}
    recent_costs = merged.get("last24hCostsByCurrency") or {}
    merged["totalCost"] = round(float(costs.get("USD") or 0.0), 4)
    merged["avgCost"] = round(float(avg_costs.get("USD") or 0.0), 4)
    merged["last24hCost"] = round(float(recent_costs.get("USD") or 0.0), 4)
    return merged


def _normalize_utc_datetime(value: Any) -> datetime | None:
    """时间字段归一（PanWeiDB 读回 ISO 字符串，Mongo 时代是 datetime）。"""
    return parse_utc_datetime(value)


def _format_utc_datetime(value: Any) -> str | None:
    normalized = _normalize_utc_datetime(value)
    if normalized is None:
        return None
    return normalized.isoformat().replace("+00:00", "Z")


@router.get("/token-usage", dependencies=[Depends(report_slot)])
async def list_token_usage(
    current_user: dict[str, Any] = Depends(get_current_admin_user),
    tenantId: str = Query(default=""),
    departmentId: str = Query(default=""),
    userId: str = Query(default=""),
    modelName: str = Query(default=""),
    stage: str = Query(default=""),
    statusText: str = Query(default="", alias="status"),
    q: str = Query(default=""),
    offset: int = Query(default=0, ge=0, le=MAX_ANALYTICS_OFFSET),
    limit: int = Query(default=20, ge=1, le=200),
    category: UsageCategory = "all",
    groupBy: str = Query(default="user_request"),
    sessionId: str = Query(default=""),
    userRequestId: str = Query(default=""),
    callId: str = "",
) -> dict[str, Any]:
    access = permissions(current_user)
    grouped = groupBy in {"user_request", "session"}
    if not grouped:
        require(access, "calls")
    db = get_db()
    usage_coll = db.token_usage_logs
    user_coll = db[USER_COLLECTION]
    user_org_rel_coll = db[USER_ORG_REL_COLLECTION]
    dept_coll = db[DEPARTMENT_COLLECTION]

    scope_match, resolved_tenant_id = _resolve_main_scope(current_user, tenantId)

    match: dict[str, Any] = {**scope_match, **category_filter(category)}
    if modelName.strip():
        match["model_name"] = modelName.strip()
    if userId.strip():
        match["user_id"] = userId.strip()
    if stage.strip():
        match["stage"] = stage.strip()
    requested_status = statusText.strip()

    if callId.strip():
        match["request_id"] = callId.strip()
    session_id_val = sessionId.strip()
    if session_id_val:
        match["session_id"] = session_id_val
    user_request_id_val = userRequestId.strip()
    if user_request_id_val:
        match["user_request_id"] = user_request_id_val

    department_id = departmentId.strip()
    if department_id:
        allowed_user_ids = await department_user_ids(db, resolved_tenant_id, department_id)
        match["user_id"] = (
            {"$in": [userId.strip()] if userId.strip() in allowed_user_ids else []}
            if userId.strip() else {"$in": allowed_user_ids}
        )

    match = scoped(current_user, "detail", match, "user_id")
    if "detail" in current_user.get("_limits", {}) and current_user["_limits"]["detail"] is not None:
        scope_match = scoped(current_user, "detail", scope_match, "user_id")
    keyword = q.strip()
    if keyword:
        from app.services.token_question_search import question_keys

        regex = _escape_regex(keyword)
        terms = [{key: regex} for key in ("model_name", "stage", "status", "request_id", "trace_id", "user_request_id")]
        if access["content"] and category != "other":
            try:
                keys = await question_keys(db, resolved_tenant_id, regex)
            except Exception as exc:  # PanWeiDB(pg_compat) 不支持 $lookup 聚合，退化为字段匹配
                logging.getLogger(__name__).info("question_keys unavailable: %s", type(exc).__name__)
                keys = []
            if keys:
                terms.append({"user_request_id": {"$in": keys}})
        match = {"$and": [match, {"$or": terms}]}

    from app.services.token_report import report
    from app.product.extensions import get_admin_product_extension

    reader = get_admin_product_extension().token_report_reader
    cached = None
    if reader and current_user.get("_limits", {}).get("detail") is None and grouped and match == scope_match and not requested_status:
        cached = await reader(db, resolved_tenant_id, offset, limit)
    rows, total, summary = cached or await report(
        db, match, grouped, requested_status, resolved_tenant_id, offset, limit)
    summary = _merge_legacy_cost_fields(summary)

    user_ids = list({str(row.get("user_id") or "").strip() for row in rows if str(row.get("user_id") or "").strip()})
    user_oid_map = {uid: to_backend_id(uid) for uid in user_ids if is_valid_backend_id(uid)}
    user_docs = []
    if user_oid_map:
        user_docs = await user_coll.find({"_id": {"$in": list(user_oid_map.values())}}).to_list(length=20000)
    user_map: dict[str, dict[str, Any]] = {str(doc.get("_id")): doc for doc in user_docs}

    rel_rows = await user_org_rel_coll.find({"user_id": {"$in": user_ids}}).to_list(length=50000) if user_ids else []
    rel_map: dict[tuple[str, str], str] = {}
    dept_ids = set[str]()
    for rel in rel_rows:
        rel_user_id = str(rel.get("user_id") or "")
        rel_tenant_id = str(rel.get("tenant_id") or "")
        rel_org_id = str(rel.get("org_id") or "")
        if not rel_user_id or not rel_org_id:
            continue
        dept_ids.add(rel_org_id)
        key = (rel_user_id, rel_tenant_id)
        if key not in rel_map:
            rel_map[key] = rel_org_id

    dept_oid_map = {dept_id: to_backend_id(dept_id) for dept_id in dept_ids if is_valid_backend_id(dept_id)}
    dept_docs = []
    if dept_oid_map:
        dept_docs = await dept_coll.find({"_id": {"$in": list(dept_oid_map.values())}}, {"name": 1}).to_list(length=50000)
    dept_map = {str(doc.get("_id")): str(doc.get("name") or "") for doc in dept_docs}

    request_texts = await load_user_request_texts(rows, resolved_tenant_id) if grouped and access["content"] else {}
    tools = await call_tools(db, resolved_tenant_id, rows) if not grouped and access["execution"] else {}

    items: list[dict[str, Any]] = []
    for row in rows:
        row_user_id = str(row.get("user_id") or "")
        row_tenant_id = str(row.get("tenant_id") or "")
        user_doc = user_map.get(row_user_id, {})
        user_name = (
            str(user_doc.get("name") or "")
            or str(user_doc.get("login_name") or "")
            or str(user_doc.get("mobile") or "")
            or f"用户 {row_user_id[-6:]}" if row_user_id else "未知用户"
        )
        dept_id = rel_map.get((row_user_id, row_tenant_id), "")
        dept_name = dept_map.get(dept_id, "未分配部门") if dept_id else "未分配部门"
        created_at = row.get("created_at")
        start_time = _to_ms(row.get("start_time"))
        end_time = _to_ms(row.get("end_time"))
        duration_ms = max(0, end_time - start_time) if start_time and end_time else 0
        user_request_id = str(row.get("user_request_id") or "").strip()
        title = safe_text(request_texts.get(user_request_id, ""))
        items.append(
            {
                "requestId": str(row.get("request_id") or ""),
                "userRequestId": user_request_id,
                "tenantId": row_tenant_id,
                "mainName": row_tenant_id or "默认企业",
                "userName": user_name,
                "departmentName": dept_name,
                "modelName": str(row.get("model_name") or ""),
                "stage": str(row.get("stage") or ""),
                "category": usage_category(row),
                "status": str(row.get("status") or ""),
                "requestTitle": title,
                "promptPreview": title,
                "tools": tools.get(row.get("request_id"), []),
                "callKind": row.get("call_kind", "") if not grouped and access["execution"] else "",
                "caption": safe_text(row.get("call_caption"))[:121]
                if not grouped and access["execution"] and access["content"] else "",
                "totalTokens": int(row.get("total_tokens") or 0),
                "promptTokens": int(row.get("prompt_tokens") or 0),
                "completionTokens": int(row.get("completion_tokens") or 0),
                "createdAt": _format_utc_datetime(created_at),
                "durationMs": duration_ms,
                "calls": int(row.get("calls") or 1),
                "sessionId": str(row.get("session_id") or ""),
            }
        )

    enterprises = [resolved_tenant_id] if total else []
    if not total and (match != scope_match or requested_status):
        if await usage_coll.find_one(scope_match, {"_id": 1}):
            enterprises = [resolved_tenant_id]
    models = summary.get("_modelOptions")
    if models is not None:
        summary = {k: v for k, v in summary.items() if k != "_modelOptions"}
    else:
        model_scope_match = dict(scope_match)
        if resolved_tenant_id:
            model_scope_match["tenant_id"] = resolved_tenant_id
        models = sorted(str(item) for item in await usage_coll.distinct("model_name", model_scope_match)
                        if str(item or "").strip())[:200]

    department_options: list[dict[str, str]] = []
    if resolved_tenant_id:
        dept_cursor = dept_coll.find({"tenant_id": resolved_tenant_id}, {"name": 1}).sort("created_at", 1)
        dept_rows = await dept_cursor.to_list(length=5000)
        department_options = [
            {"label": str(row.get("name") or ""), "value": str(row.get("_id"))}
            for row in dept_rows if str(row.get("name") or "").strip()
        ]

    statuses = ["completed", "user_cancelled", "runtime_error", "network_error"]

    return {
        "summary": visible_summary(summary, access),
        "permissions": access,
        "items": items,
        "offset": offset,
        "limit": limit,
        "total": total,
        "hasMore": offset + len(items) < total,
        "filterOptions": {
            "enterprises": [{"label": item, "value": item} for item in enterprises],
            "departments": department_options,
            "users": [],
            "models": [{"label": item, "value": item} for item in models],
            "stages": [],
            "statuses": [{"label": item, "value": item} for item in statuses],
        },
    }


@router.get("/token-usage/{request_id}")
async def get_token_usage_detail(
    request_id: str,
    current_user: dict[str, Any] = Depends(get_current_admin_user),
) -> dict[str, Any]:
    access = permissions(current_user)
    require(access, "calls")
    row = await _authorized_call(request_id, current_user, include_content=access["content"])

    # 035 T024/T025: expose the single-call cost and its attribution dimensions so
    # the drilldown and the 043 trace viewer read the same data source.
    # 内容类字段（prompt / 请求响应体）走 token_audit 的 content 授权。
    payload = {
        "requestId": str(row.get("request_id") or ""),
        "stage": row.get("stage"),
        "status": row.get("status"),
        "modelName": str(row.get("model_name") or ""),
        "totalTokens": int(row.get("total_tokens") or 0),
        "promptTokens": int(row.get("prompt_tokens") or 0),
        "completionTokens": int(row.get("completion_tokens") or 0),
        "costUsd": _cost_usd(row) if access["cost"] else 0.0,
        "agentId": str(row.get("agent_id") or row.get("node_id") or ""),
        "skillId": str(row.get("skill_id") or ""),
        "projectId": str(row.get("project_id") or row.get("workspace_id") or ""),
    }
    if access["content"]:
        payload.update(
            {
                "prompt": str(row.get("prompt") or ""),
                "requestPayload": row.get("request_payload") or {},
                "responsePayload": row.get("response_payload") or {},
            }
        )
    return payload


async def _authorized_call(request_id: str, current_user: dict, *, include_content: bool = False) -> dict:
    tenant = str(current_user.get("tenant_id") or "default")
    # 内容类字段只有拿到 token_audit 的 content 授权才读出来（mogo 的钻取视图需要
    # prompt / 请求响应体；上游默认投影掉这三列）。
    projection: dict[str, int] | None = None if include_content else {
        "request_payload": 0, "response_payload": 0, "prompt": 0,
    }
    row = await get_db().token_usage_logs.find_one(
        scoped(current_user, "detail", {"tenant_id": tenant, "request_id": request_id}, "user_id"),
        projection,
    )
    if not row:
        raise HTTPException(404, "Request unavailable")
    return row


@router.get("/token-usage/{request_id}/chat-history")
async def get_session_chat_history(
    request_id: str,
    request: Request,
    sessionId: str = Query(default=""),
    userRequestId: str = Query(default=""),
    current_user: dict[str, Any] = Depends(get_current_admin_user),
) -> dict[str, Any]:
    access = permissions(current_user)
    require(access, "content")
    row = await _authorized_call(request_id, current_user)
    data = await load_visible_turn(
        get_db(), row, str(row.get("tenant_id") or ""), language=request.headers.get("accept-language") or "zh",
        allow_estimate=False,
    )
    return {
        "sessionId": data["sessionId"],
        "title": data["title"],
        "hasTitle": data["hasTitle"],
        "match": data["match"],
        "messages": data["messages"],
    }
