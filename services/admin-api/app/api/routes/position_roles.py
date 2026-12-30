from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.product.authorization import scoped
from app.api.deps import get_current_admin_user
from app.api.routes.knowledge_documents import validate_batch_size
from app.core.db import get_db
from app.position_roles.constants import AGENT_CAPABILITY_KEYS, MIGRATION_COLLECTION, POSITION_ROLE_COLLECTION, USER_OVERRIDE_COLLECTION, USER_ROLE_COLLECTION
from app.position_roles.service import PositionRoleService
from app.position_roles.repository import utcnow
from app.services.organization_tools import organization_tool_query

router = APIRouter()

# Hard caps for bulk-id request fields to bound per-request memory and write amplification.
MAX_TOOL_IDS = 500
MAX_SKILL_IDS = 500
MAX_ROLE_IDS = 200
MAX_USER_IDS = 1000
MAX_CAPABILITY_KEYS = 200


class PositionRolePayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    status: str = Field(default="active", pattern=r"^(active|disabled)$")
    capabilities: dict[str, bool] = Field(default_factory=dict)
    toolAccessMode: str = Field(default="selected", pattern=r"^(all|selected)$")
    toolIds: list[str] = Field(default_factory=list, max_length=MAX_TOOL_IDS)
    skillAccessMode: str = Field(default="selected", pattern=r"^(all|selected)$")
    skillIds: list[str] = Field(default_factory=list, max_length=MAX_SKILL_IDS)


class RoleCopyPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class RoleStatusPayload(BaseModel):
    enabled: bool


class UserRoleAssignmentPayload(BaseModel):
    primaryRoleId: str = Field(min_length=1)
    roleIds: list[str] = Field(min_length=1, max_length=MAX_ROLE_IDS)


class BulkRoleAssignmentPayload(BaseModel):
    userIds: list[str] = Field(min_length=1, max_length=MAX_USER_IDS)
    primaryRoleId: str = Field(min_length=1)
    roleIds: list[str] = Field(min_length=1, max_length=MAX_ROLE_IDS)


class CapabilityOverridePayload(BaseModel):
    allowCapabilities: list[str] = Field(default_factory=list, max_length=MAX_CAPABILITY_KEYS)
    denyCapabilities: list[str] = Field(default_factory=list, max_length=MAX_CAPABILITY_KEYS)
    allowToolIds: list[str] = Field(default_factory=list, max_length=MAX_TOOL_IDS)
    denyToolIds: list[str] = Field(default_factory=list, max_length=MAX_TOOL_IDS)
    allowSkillIds: list[str] = Field(default_factory=list, max_length=MAX_SKILL_IDS)
    denySkillIds: list[str] = Field(default_factory=list, max_length=MAX_SKILL_IDS)
    effectiveAt: datetime | None = None
    expiresAt: datetime | None = None
    reason: str = Field(min_length=1, max_length=1000)


def _aware_utc(value: datetime | None, fallback: datetime | None = None) -> datetime | None:
    resolved = value if value is not None else fallback
    if resolved is None:
        return None
    if resolved.tzinfo is None:
        return resolved.replace(tzinfo=timezone.utc)
    return resolved.astimezone(timezone.utc)


def _tenant_id(user: dict[str, Any]) -> str:
    return str(user.get("tenant_id") or "default")


def _actor(user: dict[str, Any]) -> str:
    return str(user.get("username") or user.get("_id") or "admin")


@router.get("")
async def list_roles(current_user: dict = Depends(get_current_admin_user)) -> list[dict[str, Any]]:
    rows = await PositionRoleService().list_roles(_tenant_id(current_user))
    ids = current_user.get("_limits", {}).get("organizations/position-roles")
    if ids is not None:
        rows = [row for row in rows if row["id"] in ids]
    if current_user.get("_role_options"):
        return [{k: r[k] for k in ("id", "name", "status") if k in r} for r in rows]
    return rows


@router.post("", status_code=201)
async def create_role(payload: PositionRolePayload, current_user: dict = Depends(get_current_admin_user)) -> dict[str, Any]:
    return await PositionRoleService().create_role(_tenant_id(current_user), {**payload.model_dump(), "admin_owner_id": str(current_user.get("_id", ""))}, _actor(current_user))


@router.put("/{role_id}")
async def update_role(role_id: str, payload: PositionRolePayload, current_user: dict = Depends(get_current_admin_user)) -> dict[str, Any]:
    return await PositionRoleService().update_role(_tenant_id(current_user), role_id, payload.model_dump(), _actor(current_user))


@router.post("/{role_id}/copy", status_code=201)
async def copy_role(role_id: str, payload: RoleCopyPayload, current_user: dict = Depends(get_current_admin_user)) -> dict[str, Any]:
    return await PositionRoleService().copy_role(_tenant_id(current_user), role_id, payload.name, _actor(current_user))


@router.patch("/{role_id}/status")
async def update_role_status(role_id: str, payload: RoleStatusPayload, current_user: dict = Depends(get_current_admin_user)) -> dict[str, bool]:
    await PositionRoleService().set_status(_tenant_id(current_user), role_id, payload.enabled, _actor(current_user))
    return {"success": True}


@router.delete("/{role_id}")
async def delete_role(role_id: str, current_user: dict = Depends(get_current_admin_user)) -> dict[str, bool]:
    await PositionRoleService().delete_role(_tenant_id(current_user), role_id, _actor(current_user))
    return {"success": True}


@router.get("/catalog/resources")
async def resource_catalog(current_user: dict = Depends(get_current_admin_user)) -> dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    db = get_db()
    tools = await db.external_tools.find(organization_tool_query(tenant_id, status="active")).sort("name", 1).to_list(length=5000)
    skills = await db.skills.find({"tenant_id": tenant_id, "enabled": True}).sort("name", 1).to_list(length=5000)
    return {
        "tools": [{"id": str(row.get("_id")), "name": row.get("name", ""), "type": row.get("type", "http")} for row in tools],
        "skills": [{"id": str(row.get("_id")), "name": row.get("name", ""), "type": row.get("type", "")} for row in skills],
    }


@router.get("/assignments/pending")
async def pending_assignments(current_user: dict = Depends(get_current_admin_user)) -> dict[str, Any]:
    tenant_id = _tenant_id(current_user)
    db = get_db()
    assigned = await db[USER_ROLE_COLLECTION].distinct("user_id", {"tenant_id": tenant_id})
    query: dict[str, Any] = {"tenant_id": tenant_id, "status": {"$ne": "deleted"}}
    if assigned:
        from app.core.ids import is_valid_backend_id, to_backend_id
        query["_id"] = {"$nin": [to_backend_id(item) for item in assigned if is_valid_backend_id(item)]}
    rows = await db.end_users.find(scoped(current_user, "users", query)).sort("updated_at", -1).to_list(length=5000)
    migration = await db[MIGRATION_COLLECTION].find_one({"tenant_id": tenant_id})
    return {
        "count": len(rows),
        "migrationStatus": str((migration or {}).get("status") or "pending"),
        "users": [{"id": str(row.get("_id")), "name": row.get("name", ""), "loginName": row.get("login_name", "")} for row in rows],
    }


@router.post("/assignments/migration/complete")
async def complete_assignment_migration(current_user: dict = Depends(get_current_admin_user)) -> dict[str, bool]:
    tenant_id = _tenant_id(current_user)
    db = get_db()
    assigned = await db[USER_ROLE_COLLECTION].distinct("user_id", {"tenant_id": tenant_id})
    query: dict[str, Any] = {"tenant_id": tenant_id, "status": {"$ne": "deleted"}}
    if assigned:
        from app.core.ids import is_valid_backend_id, to_backend_id
        query["_id"] = {"$nin": [to_backend_id(item) for item in assigned if is_valid_backend_id(item)]}
    pending_count = await db.end_users.count_documents(query)
    if pending_count:
        raise HTTPException(status_code=409, detail=f"仍有 {pending_count} 名员工未分配岗位角色")
    repository = PositionRoleService().repository
    await repository.complete_migration(tenant_id, _actor(current_user))
    await repository.audit(tenant_id, _actor(current_user), "complete_migration", "position_role_migration", tenant_id, {})
    return {"success": True}


@router.put("/assignments/users/{user_id}")
async def assign_user_roles(user_id: str, payload: UserRoleAssignmentPayload, current_user: dict = Depends(get_current_admin_user)) -> dict[str, bool]:
    service = PositionRoleService()
    tenant_id = _tenant_id(current_user)
    await service.validate_roles(tenant_id, payload.roleIds, payload.primaryRoleId)
    await service.repository.replace_user_roles(tenant_id, user_id, payload.roleIds, payload.primaryRoleId, actor=_actor(current_user))
    await service.repository.audit(tenant_id, _actor(current_user), "assign", "employee_position_roles", user_id, payload.model_dump())
    return {"success": True}


@router.post("/assignments/bulk")
async def bulk_assign_roles(payload: BulkRoleAssignmentPayload, current_user: dict = Depends(get_current_admin_user)) -> dict[str, int]:
    service = PositionRoleService()
    tenant_id = _tenant_id(current_user)
    # 025 T027 / FR-14：批量分配上限 100，超限 422（结构化 detail），不静默截断。
    validate_batch_size(payload.userIds, field="userIds", path="/position-roles/assignments/bulk")
    await service.validate_roles(tenant_id, payload.roleIds, payload.primaryRoleId)
    # 006 FR-6: 批量分配改为原子 bulk_write，失败时整体回滚而非部分写。
    assignments = [
        {"user_id": uid, "role_ids": payload.roleIds, "primary_role_id": payload.primaryRoleId}
        for uid in dict.fromkeys(payload.userIds)
    ]
    await service.repository.bulk_replace_user_roles(tenant_id, assignments, actor=_actor(current_user))
    await service.repository.audit(tenant_id, _actor(current_user), "bulk_assign", "employee_position_roles", "bulk", payload.model_dump())
    return {"updated": len(set(payload.userIds))}


@router.post("/assignments/users/{user_id}/overrides", status_code=201)
async def create_override(user_id: str, payload: CapabilityOverridePayload, current_user: dict = Depends(get_current_admin_user)) -> dict[str, str]:
    tenant_id = _tenant_id(current_user)
    now = utcnow()
    effective_at = _aware_utc(payload.effectiveAt, now)
    expires_at = _aware_utc(payload.expiresAt)
    if expires_at is not None and expires_at <= effective_at:
        raise HTTPException(status_code=400, detail="失效时间必须晚于生效时间")
    unknown_capabilities = (set(payload.allowCapabilities) | set(payload.denyCapabilities)) - set(AGENT_CAPABILITY_KEYS)
    if unknown_capabilities:
        raise HTTPException(status_code=400, detail="包含未知的 Agent 能力")
    if set(payload.allowCapabilities) & set(payload.denyCapabilities):
        raise HTTPException(status_code=400, detail="同一能力不能同时允许和禁止")
    await PositionRoleService().validate_resource_ids(
        tenant_id,
        list(dict.fromkeys(payload.allowToolIds + payload.denyToolIds)),
        list(dict.fromkeys(payload.allowSkillIds + payload.denySkillIds)),
    )
    import uuid
    override_id = uuid.uuid4().hex
    doc = {
        "_id": override_id,
        "tenant_id": tenant_id,
        "user_id": user_id,
        "status": "active",
        "allow_capabilities": payload.allowCapabilities,
        "deny_capabilities": payload.denyCapabilities,
        "allow_tool_ids": payload.allowToolIds,
        "deny_tool_ids": payload.denyToolIds,
        "allow_skill_ids": payload.allowSkillIds,
        "deny_skill_ids": payload.denySkillIds,
        "effective_at": effective_at,
        "expires_at": expires_at,
        "reason": payload.reason,
        "created_by": _actor(current_user),
        "created_at": now,
        "updated_at": now,
    }
    db = get_db()
    await db[USER_OVERRIDE_COLLECTION].insert_one(doc)
    await PositionRoleService().repository.audit(tenant_id, _actor(current_user), "grant_override", "employee", user_id, {**payload.model_dump(mode="json"), "overrideId": override_id})
    return {"id": override_id}


@router.get("/assignments/users/{user_id}/overrides")
async def list_user_overrides(user_id: str, current_user: dict = Depends(get_current_admin_user)) -> list[dict[str, Any]]:
    tenant_id = _tenant_id(current_user)
    rows = await get_db()[USER_OVERRIDE_COLLECTION].find({"tenant_id": tenant_id, "user_id": user_id}).sort("created_at", -1).to_list(length=500)
    now = utcnow()
    return [{
        "id": str(row.get("_id") or ""),
        "status": "expired" if str(row.get("status") or "active") == "active" and row.get("expires_at") and _aware_utc(row.get("expires_at")) <= now else str(row.get("status") or "active"),
        "allowCapabilities": list(row.get("allow_capabilities") or []),
        "denyCapabilities": list(row.get("deny_capabilities") or []),
        "allowToolIds": list(row.get("allow_tool_ids") or []),
        "denyToolIds": list(row.get("deny_tool_ids") or []),
        "allowSkillIds": list(row.get("allow_skill_ids") or []),
        "denySkillIds": list(row.get("deny_skill_ids") or []),
        "effectiveAt": row.get("effective_at").isoformat() if row.get("effective_at") else "",
        "expiresAt": row.get("expires_at").isoformat() if row.get("expires_at") else "",
        "reason": str(row.get("reason") or ""),
        "createdBy": str(row.get("created_by") or ""),
        "createdAt": row.get("created_at").isoformat() if row.get("created_at") else "",
    } for row in rows]


@router.delete("/assignments/overrides/{override_id}")
async def revoke_override(override_id: str, current_user: dict = Depends(get_current_admin_user)) -> dict[str, bool]:
    tenant_id = _tenant_id(current_user)
    db = get_db()
    result = await db[USER_OVERRIDE_COLLECTION].update_one(
        {"_id": override_id, "tenant_id": tenant_id},
        {"$set": {"status": "revoked", "revoked_at": utcnow(), "updated_at": utcnow(), "revoked_by": _actor(current_user)}},
    )
    if not result.matched_count:
        raise HTTPException(status_code=404, detail="特殊授权不存在")
    await PositionRoleService().repository.audit(tenant_id, _actor(current_user), "revoke_override", "capability_override", override_id, {})
    return {"success": True}
