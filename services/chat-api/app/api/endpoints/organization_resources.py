"""Organization resource views for end users (045 P2, 设计稿 §5).

Read-only catalog of skills / external-tools / models provided by the
current tenant's organization, visible under the corresponding "我的 X"
page in user-web.  Write operations are intentionally absent — writes
stay in the personal views.

Auth: terminal-user session JWT passed via ``Authorization`` header.
Tenant isolation is enforced by resolving tenant_id from the session,
not by trusting client-supplied values.

Metadata boundary: responses expose name / description / category /
tags / version or state + usage-state hint, but **never** config
secrets, credential details, or contract payloads.  Cross-tenant lookups
fail closed with 404.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel

from app.core.db import get_db
from app.core.tenant import add_tenant_scope, resolve_tenant_id
from app.services.org_skill_adapter import organization_skill_adapter
from app.services.external_tools import external_tool_service

import re as _re


router = APIRouter(tags=["org-resources"])


class OrgListItem(BaseModel):
    id: str
    name: str
    description: str
    category: str
    tags: List[str]
    source_scope: str  # 'personal' | 'organization' | ''
    # Only returned when scoped to a specific type; omitted in mixed mode.
    skill_version: Optional[str] = None
    tool_state: Optional[str] = None
    model_provider: Optional[str] = None


# ---------------------------------------------------------------------------
# Auth helpers (mirrors ``knowledge_sources._current_scope``)
# ---------------------------------------------------------------------------

async def _parse_authorization(authorization: Optional[str]) -> Dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing_bearer_token")
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="empty_token")
    try:
        from app.services.end_user_session import resolve_session_user
        # ``resolve_session_user`` 是 async：必须 await，否则拿到的是协程对象，
        # 后续 ``.get("user")`` 会抛 AttributeError 并以 500 暴露给前端。
        # 同时它内部自行做 Bearer 提取，因此这里传原始 header 而非裸 token。
        resolved = await resolve_session_user(authorization)
        return resolved  # dict with 'user' sub-field
    except HTTPException:
        # 会话层已给出 401 语义（invalid_token / session_expired 等），原样透传。
        raise
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"invalid_session:{exc}") from exc


async def _tenant_and_user(
    authorization: Optional[str],
) -> tuple[str, str]:
    resolved = await _parse_authorization(authorization)
    user_id = str(resolved.get("user", {}).get("_id") or "")
    tenant_id = resolve_tenant_id(
        resolved.get("tenant_id") or resolved.get("user", {}).get("tenant_id"),
    )
    if not user_id:
        raise HTTPException(status_code=401, detail="no_user_in_session")
    return user_id, tenant_id


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------

def _skill_to_item(row: dict[str, Any]) -> OrgListItem:
    sid = str(row.get("_id") or row.get("id") or "")
    visibility = str(row.get("visibility") or "").lower()
    owner = str(row.get("user_id") or "").lower()
    # Organization-scope detection mirrors ``_skill_source_scope`` in skills.py.
    if visibility == "organization" or owner == "organization" or sid.startswith("org_skill:"):
        scope = "organization"
    else:
        scope = "personal"
    return OrgListItem(
        id=sid,
        name=str(row.get("name") or ""),
        description=str(row.get("description") or row.get("summary") or ""),
        category=str(row.get("category") or row.get("type") or ""),
        tags=list(str(t) for t in (row.get("tags") or [])),
        source_scope=scope,
        skill_version=str(row.get("package_version") or row.get("published_version") or ""),
    )


def _tool_to_item(row: dict[str, Any]) -> OrgListItem:
    tid = str(row.get("_id") or row.get("id") or "")
    return OrgListItem(
        id=tid,
        name=str(row.get("name") or ""),
        description=str(row.get("description") or row.get("summary") or ""),
        category=str(row.get("type") or ""),
        tags=list(str(t) for t in (row.get("tags") or [])),
        source_scope=str(row.get("scope") or "organization"),
        tool_state=str(row.get("status") or row.get("state") or ""),
    )


def _model_to_item(row: dict[str, Any]) -> OrgListItem:
    mid = str(row.get("_id") or row.get("id") or "")
    return OrgListItem(
        id=mid,
        name=str(row.get("name") or ""),
        description=str(row.get("description") or ""),
        category=str(row.get("provider_type") or row.get("runtime_kind") or ""),
        tags=list(str(t) for t in (row.get("tags") or [])),
        source_scope="organization",
        model_provider=str(row.get("model_source") or row.get("provider_type") or ""),
    )


# ---------------------------------------------------------------------------
# GET /organization-skills/catalog
# ---------------------------------------------------------------------------

@router.get("/organization-skills/catalog")
async def list_organization_skills_catalog(
    keyword: str = "",
    category: str = "",
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=20, ge=1, le=100),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """组织技能只读清单（045 P2）。

    仅展示组织侧集合中的活跃资产（``visibility=organization``），按名称 /
    描述模糊匹配；跨租户 fail-closed，不泄露存在性。使用态提示由
    ``source_scope`` 字段给出。
    """
    user_id, tenant_id = await _tenant_and_user(authorization)
    # Organization-side collection (same filter used by portal listings).
    db = get_db()
    query: Dict[str, Any] = {
        "tenant_id": resolve_tenant_id(tenant_id),
        "visibility": "organization",
        "$or": [
            {"enabled": True},
            {"is_active": True},
        ],
    }
    needle = str(keyword or "").strip()[:120]
    if needle:
        pattern = {"$regex": _re.escape(needle), "$options": "i"}
        query["$and"] = [{"$or": [{"name": pattern}, {"description": pattern}]}]
    if str(category or "").strip():
        query["category"] = str(category).strip()
    collection = db.skills
    total = await collection.count_documents(query)
    rows = (
        await collection.find(add_tenant_scope(query, tenant_id))
        .sort("updated_at", -1)
        .skip((page - 1) * pageSize)
        .limit(pageSize)
        .to_list(length=pageSize)
    )
    items = [_skill_to_item(dict(r)) for r in rows]
    return {
        "items": [it.model_dump() for it in items],
        "total": int(total),
        "page": int(page),
        "pageSize": int(pageSize),
    }


# ---------------------------------------------------------------------------
# GET /organization-tools/catalog
# ---------------------------------------------------------------------------

@router.get("/organization-tools/catalog")
async def list_organization_tools_catalog(
    keyword: str = "",
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=20, ge=1, le=100),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """组织工具只读清单（045 P2）。

    查 ``external_tools`` 中 ``scope=organization`` 且状态为 active 的记录。
    不使用 ``enabled_only=True`` 以免错过历史已启用记录；只看状态。
    """
    user_id, tenant_id = await _tenant_and_user(authorization)
    db = get_db()
    base_query: Dict[str, Any] = {
        "tenant_id": resolve_tenant_id(tenant_id),
        "scope": "organization",
        "status": "active",
    }
    needle = str(keyword or "").strip()[:120]
    if needle:
        pattern = {"$regex": _re.escape(needle), "$options": "i"}
        base_query["$or"] = [{"name": pattern}, {"description": pattern}]
    total = await db.external_tools.count_documents(base_query)
    rows = (
        await db.external_tools.find(add_tenant_scope(base_query, tenant_id))
        .sort("updated_at", -1)
        .skip((page - 1) * pageSize)
        .limit(pageSize)
        .to_list(length=pageSize)
    )
    items = [_tool_to_item(dict(r)) for r in rows]
    return {
        "items": [it.model_dump() for it in items],
        "total": int(total),
        "page": int(page),
        "pageSize": int(pageSize),
    }


# ---------------------------------------------------------------------------
# GET /models/available-by-org
# ---------------------------------------------------------------------------

class ModelFilter(BaseModel):
    provider: str = ""
    kind: str = ""  # 'chat' | 'image' | ''


@router.get("/models/available-by-org")
async def list_organization_models_catalog(
    filter_json: str = "",
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=20, ge=1, le=100),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """组织模型只读清单（045 P2）。

    返回当前租户下的可用模型元数据，不含凭证与连接细节。支持按
    provider / kind 过滤。
    """
    user_id, tenant_id = await _tenant_and_user(authorization)
    db = get_db()
    try:
        filt = ModelFilter.model_validate_json(filter_json or "{}")
    except Exception:
        filt = ModelFilter()
    base_query: Dict[str, Any] = {
        "tenant_id": resolve_tenant_id(tenant_id),
        "deleted_at": None,
    }
    if str(filt.provider or "").strip():
        base_query["provider_type"] = str(filt.provider).strip()
    if str(filt.kind or "").strip():
        k = str(filt.kind).strip().lower()
        base_query["$or"] = [
            {"capability": k},
            {"model_source": k},
        ]
    total = await db.models.count_documents(base_query)
    rows = (
        await db.models.find(add_tenant_scope(base_query, tenant_id))
        .sort("updated_at", -1)
        .skip((page - 1) * pageSize)
        .limit(pageSize)
        .to_list(length=pageSize)
    )
    items = [_model_to_item(dict(r)) for r in rows]
    return {
        "items": [it.model_dump() for it in items],
        "total": int(total),
        "page": int(page),
        "pageSize": int(pageSize),
    }


# ---------------------------------------------------------------------------
# Contract test fixture (shared predicate) — exposed as tiny helper
# ---------------------------------------------------------------------------

@router.get("/_health/check-catalog-ready")
async def check_catalog_ready(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """仅供契约测试/启动探针使用：确认 session 可解析、组织目录可访问。"""
    _, tenant_id = await _tenant_and_user(authorization)
    db = get_db()
    # Minimal existence probe — no sensitive data leaked.
    skills_count = await db.skills.count_documents({
        "tenant_id": resolve_tenant_id(tenant_id),
        "visibility": "organization",
    })
    tools_count = await db.external_tools.count_documents({
        "tenant_id": resolve_tenant_id(tenant_id),
        "scope": "organization",
        "status": "active",
    })
    return {
        "code": 0,
        "data": {
            "tenant_id": tenant_id,
            "skills_available": skills_count,
            "tools_available": tools_count,
            "mode": "org_resource_view_v1",
        },
    }
