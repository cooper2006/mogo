from __future__ import annotations

from datetime import datetime, timezone

from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from pymongo.errors import DuplicateKeyError

from app.api.deps import get_current_admin_user
from app.api.time_utils import utc_iso
from app.core.db import get_db
from app.security.response_policy import format_account_by_role
from app.repositories.org_user_repository import (
    RESERVED_PLATFORM_ROLE_NAMES,
    count_accounts_by_group_code,
    create_account,
    create_account_group,
    delete_account,
    delete_account_group,
    find_account_by_id,
    find_account_by_username,
    find_group_by_code,
    find_group_by_id,
    list_account_groups,
    list_accounts,
    update_account,
    update_account_group,
)

router = APIRouter()


def _as_time(value: datetime | None) -> str:
    return utc_iso(value)


def _format_group(doc: dict) -> dict[str, object]:
    return {
        "id": str(doc["_id"]),
        "tenantId": doc.get("tenant_id", ""),
        "name": doc.get("name", ""),
        "code": doc.get("code", ""),
        "description": doc.get("description", ""),
        "accountCount": doc.get("account_count", 0),
        "updatedAt": _as_time(doc.get("updated_at")),
    }


def _format_account(doc: dict, group_name_map: dict[str, str]) -> dict[str, object]:
    group_code = doc.get("group_code", "")
    return {
        "id": str(doc["_id"]),
        "tenantId": doc.get("tenant_id", ""),
        "username": doc.get("username", ""),
        "displayName": doc.get("display_name", ""),
        "email": doc.get("email", ""),
        "phone": doc.get("phone", ""),
        "groupCode": group_code,
        "groupName": group_name_map.get(group_code, group_code),
        "roleName": doc.get("role_name", ""),
        "status": doc.get("status", "active"),
        "isProtected": bool(doc.get("is_protected", False)),
        "updatedAt": _as_time(doc.get("updated_at")),
    }


class AccountGroupCreatePayload(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=200)


class AccountGroupUpdatePayload(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=200)


class AccountCreatePayload(BaseModel):
    username: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9._\-]+$")
    displayName: str = Field(min_length=1, max_length=64)
    email: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=32)
    groupCode: str = Field(min_length=1, max_length=64)
    roleName: str = Field(min_length=1, max_length=64)
    status: str = Field(default="active", pattern=r"^(active|disabled)$")
    initialPassword: str = Field(min_length=10, max_length=128)

    @field_validator("roleName")
    @classmethod
    def _reject_reserved_platform_role(cls, value: str) -> str:
        if value.strip() in RESERVED_PLATFORM_ROLE_NAMES:
            raise ValueError("reserved_platform_role_forbidden")
        return value


class AccountUpdatePayload(BaseModel):
    displayName: str = Field(min_length=1, max_length=64)
    email: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=32)
    groupCode: str = Field(min_length=1, max_length=64)
    roleName: str = Field(min_length=1, max_length=64)
    status: str = Field(default="active", pattern=r"^(active|disabled)$")

    @field_validator("roleName")
    @classmethod
    def _reject_reserved_platform_role(cls, value: str) -> str:
        if value.strip() in RESERVED_PLATFORM_ROLE_NAMES:
            raise ValueError("reserved_platform_role_forbidden")
        return value


@router.get("/account-groups")
async def get_account_groups(current_user: dict = Depends(get_current_admin_user)) -> list[dict[str, object]]:
    tenant_id = str(current_user.get("tenant_id", "default"))
    groups = await list_account_groups(tenant_id)
    result: list[dict[str, object]] = []
    for group in groups:
        count = await count_accounts_by_group_code(group.get("code", ""), tenant_id)
        group["account_count"] = count
        result.append(_format_group(group))
    return result


@router.post("/account-groups", status_code=status.HTTP_201_CREATED)
async def post_account_group(
    payload: AccountGroupCreatePayload,
    current_user: dict = Depends(get_current_admin_user),
) -> dict[str, object]:
    tenant_id = str(current_user.get("tenant_id", "default"))
    try:
        created = await create_account_group({**payload.model_dump(), "tenant_id": tenant_id, "status": "active"})
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="账号组创建失败，请重试") from exc
    created["account_count"] = 0
    return _format_group(created)


@router.put("/account-groups/{group_id}")
async def put_account_group(
    group_id: str,
    payload: AccountGroupUpdatePayload,
    current_user: dict = Depends(get_current_admin_user),
) -> dict[str, object]:
    tenant_id = str(current_user.get("tenant_id", "default"))
    try:
        ok = await update_account_group(group_id, {**payload.model_dump(), "tenant_id": tenant_id, "status": "active"})
    except InvalidId as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="账号组ID无效") from exc
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="账号组不存在")
    updated = await find_group_by_id(group_id, tenant_id)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="账号组不存在")
    updated["account_count"] = await count_accounts_by_group_code(updated.get("code", ""), tenant_id)
    return _format_group(updated)


@router.delete("/account-groups/{group_id}")
async def remove_account_group(
    group_id: str,
    current_user: dict = Depends(get_current_admin_user),
) -> dict[str, bool]:
    tenant_id = str(current_user.get("tenant_id", "default"))
    try:
        ok = await delete_account_group(group_id, tenant_id)
    except InvalidId as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="账号组ID无效") from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="账号组不存在")
    return {"success": True}


@router.get("/accounts")
async def get_accounts(current_user: dict = Depends(get_current_admin_user)) -> list[dict[str, object]]:
    tenant_id = str(current_user.get("tenant_id", "default"))
    groups = await list_account_groups(tenant_id)
    group_name_map = {item.get("code", ""): item.get("name", "") for item in groups}
    accounts = await list_accounts(tenant_id)
    return [format_account_by_role(item, current_user, group_name_map) for item in accounts]


@router.post("/accounts", status_code=status.HTTP_201_CREATED)
async def post_account(
    payload: AccountCreatePayload,
    current_user: dict = Depends(get_current_admin_user),
) -> dict[str, object]:
    tenant_id = str(current_user.get("tenant_id", "default"))
    if payload.groupCode == "system_admin":
        raise HTTPException(403, "reserved_group")
    group = await find_group_by_code(payload.groupCode, tenant_id)
    if group is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="账号组不存在")
    exists = await find_account_by_username(payload.username, tenant_id)
    if exists is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="登录账号已存在")
    account_payload = {
        "_product_fields": current_user.get("_product_fields", {}),
        "username": payload.username,
        "display_name": payload.displayName,
        "email": payload.email,
        "phone": payload.phone,
        "group_code": payload.groupCode,
        "role_name": payload.roleName,
        "status": payload.status,
        "password": payload.initialPassword,
        "tenant_id": tenant_id,
    }
    try:
        created = await create_account(account_payload)
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="登录账号已存在") from exc

    return format_account_by_role(created, current_user, {group.get("code", ""): group.get("name", "")})


@router.put("/accounts/{account_id}")
async def put_account(
    account_id: str,
    payload: AccountUpdatePayload,
    current_user: dict = Depends(get_current_admin_user),
) -> dict[str, object]:
    tenant_id = str(current_user.get("tenant_id", "default"))
    if payload.groupCode == "system_admin":
        raise HTTPException(403, "reserved_group")
    group = await find_group_by_code(payload.groupCode, tenant_id)
    if group is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="账号组不存在")
    account = await find_account_by_id(account_id, tenant_id)
    if account and account.get("is_protected"):
        raise HTTPException(403, "protected_account")
    account_payload = {
        "_product_fields": current_user.get("_product_fields", {}),
        "display_name": payload.displayName,
        "email": payload.email,
        "phone": payload.phone,
        "group_code": payload.groupCode,
        "role_name": payload.roleName,
        "status": payload.status,
        "tenant_id": tenant_id,
    }
    try:
        ok = await update_account(account_id, account_payload)
    except InvalidId as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="账号ID无效") from exc
    if not ok and current_user.get("_product_fields"):
        raise HTTPException(409, "admin_policy_changed")
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="账号不存在")
    updated = await find_account_by_id(account_id, tenant_id)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="账号不存在")
    return format_account_by_role(updated, current_user, {group.get("code", ""): group.get("name", "")})


@router.delete("/accounts/{account_id}")
async def remove_account(
    account_id: str,
    current_user: dict = Depends(get_current_admin_user),
) -> dict[str, bool]:
    tenant_id = str(current_user.get("tenant_id", "default"))
    try:
        ok = await delete_account(account_id, tenant_id)
    except InvalidId as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="账号ID无效") from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="账号不存在")
    return {"success": True}


# ==========================================
# Organization subscription billing and admin upgrade routes.
# ==========================================

@router.get("/billing")
async def get_org_billing(current_user: dict = Depends(get_current_admin_user)) -> dict[str, object]:
    """读取当前租户的组织订阅与配额。

    022 FR-15（T032 / QF-637）：GET 必须无副作用。原先组织文档不存在时会
    在这里 ``insert_one`` 惰性建库 —— 字面上违反『GET 不修改任何状态』，
    重复 GET 首次确实会产生数据变更。创建动作拆到显式的
    ``POST /billing/init``（见 :func:`init_org_billing`），
    组织不存在时这里返回 ``needsInit`` 标记而不建库。
    """
    tenant_id = str(current_user.get("tenant_id", "default"))
    db = get_db()

    org = await db["organizations"].find_one({"tenant_id": tenant_id})
    if org is None:
        # 不建库：交给 POST /billing/init 显式初始化，或租户创建流程写入。
        return {"code": 0, "data": {"needsInit": True, "tenantId": tenant_id}}

    from app.core.product_edition import billing_enabled, count_members, is_community_organization, resolve_member_limit

    current_members = await count_members(tenant_id)

    # T037: unlimited flag (decision 12: 配额默认不限额)
    points_unlimited = bool(org.get("points_unlimited", True))
    return {
        "code": 0,
        "data": {
            "tenantId": org.get("tenant_id"),
            "orgName": org.get("org_name"),
            "edition": "community" if is_community_organization(org) else str(org.get("edition") or "cloud"),
            "tier": org.get("tier", "free"),
            "billingEnabled": billing_enabled(org),
            "userLimit": await resolve_member_limit(tenant_id, org),
            "currentMembersCount": current_members,
            "totalPoints": org.get("total_points", 0),
            "usedPoints": org.get("used_points", 0),
            "unlimited": points_unlimited,
            "remainingPoints": -1 if points_unlimited else max(0, (org.get("total_points") or 0) - (org.get("used_points") or 0)),
            "isOwnModel": bool(org.get("is_own_model", False)),
        }
    }


@router.post("/billing/init")
async def init_org_billing(current_user: dict = Depends(get_current_admin_user)) -> dict[str, object]:
    """显式初始化当前租户的组织文档（022 FR-15 / T032）。

    从 ``GET /billing`` 拆出的写操作：组织文档不存在时用产品扩展的默认值建库。
    用 POST 显式声明副作用，避免 GET 重放（代理缓存、浏览器重试）意外建库。
    幂等：文档已存在时直接返回成功，不重复写入。
    """
    tenant_id = str(current_user.get("tenant_id", "default"))
    db = get_db()

    existing = await db["organizations"].find_one({"tenant_id": tenant_id})
    if existing is not None:
        return {"code": 0, "data": {"initialized": False, "alreadyExists": True}}

    from app.product.extensions import get_admin_product_extension

    now = datetime.now(timezone.utc)
    org = {
        "tenant_id": tenant_id,
        "org_name": current_user.get("org_name") or "组织空间",
        **dict(get_admin_product_extension().organization_defaults),
        "owner_user_id": str(current_user.get("_id") or ""),
        "created_at": now,
        "updated_at": now,
    }
    await db["organizations"].insert_one(org)
    return {"code": 0, "data": {"initialized": True, "tenantId": tenant_id}}
