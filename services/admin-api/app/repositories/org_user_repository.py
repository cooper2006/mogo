from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from app.core.ids import to_backend_id
from pymongo import ReturnDocument
from pymongo.errors import OperationFailure

from app.core.nosql_guard import sanitize_query_filter

from app.core.db import get_db
from app.core.security import hash_password

GROUP_COLLECTION = "admin_account_groups"
ACCOUNT_COLLECTION = "admin_accounts"
logger = logging.getLogger(__name__)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def ensure_indexes() -> None:
    db = get_db()
    try:
        # Best effort: migrate global unique indexes to tenant scoped indexes.
        try:
            await db[GROUP_COLLECTION].drop_index("code_1")
        except Exception:
            pass
        try:
            await db[ACCOUNT_COLLECTION].drop_index("username_1")
        except Exception:
            pass

        await db[GROUP_COLLECTION].create_index(
            [("tenant_id", 1), ("code", 1)],
            unique=True,
            name="tenant_id_code_unique",
        )
        await db[GROUP_COLLECTION].create_index([("tenant_id", 1), ("status", 1)], name="group_tenant_id_status")
        await db[ACCOUNT_COLLECTION].create_index(
            [("tenant_id", 1), ("username", 1)],
            unique=True,
            name="tenant_id_username_unique",
        )
        await db[ACCOUNT_COLLECTION].create_index(
            [("tenant_id", 1), ("group_code", 1)],
            name="account_tenant_id_group_code",
        )
        await db[ACCOUNT_COLLECTION].create_index(
            [("tenant_id", 1), ("status", 1)],
            name="account_tenant_id_status",
        )
    except OperationFailure as exc:
        logger.warning("org user index creation skipped: %s", exc)


async def backfill_tenant_id(default_tenant_id: str) -> None:
    """Ensure every account/group row carries a tenant_id.

    Rows that never had any tenant key fall back to the default tenant; rows
    that predate the rename already carry ``tenant_id`` after the Phase 2
    backfill, so no legacy-field mirroring is needed any more.
    """
    db = get_db()
    now = utcnow()
    await db[GROUP_COLLECTION].update_many(
        {"tenant_id": {"$exists": False}},
        {"$set": {"tenant_id": default_tenant_id, "updated_at": now}},
    )
    await db[ACCOUNT_COLLECTION].update_many(
        {"tenant_id": {"$exists": False}},
        {"$set": {"tenant_id": default_tenant_id, "updated_at": now}},
    )


async def list_account_groups(tenant_id: str) -> list[dict]:
    db = get_db()
    filter_q = sanitize_query_filter({"tenant_id": tenant_id})
    cursor = db[GROUP_COLLECTION].find(filter_q).sort("updated_at", -1)
    return await cursor.to_list(length=200)


async def find_group_by_code(code: str, tenant_id: str) -> dict | None:
    db = get_db()
    filter_q = sanitize_query_filter({"code": code, "tenant_id": tenant_id})
    return await db[GROUP_COLLECTION].find_one(filter_q)


async def find_group_by_id(group_id: str, tenant_id: str) -> dict | None:
    db = get_db()
    filter_q = sanitize_query_filter({"_id": to_backend_id(group_id), "tenant_id": tenant_id})
    return await db[GROUP_COLLECTION].find_one(filter_q)


async def create_account_group(payload: dict) -> dict:
    db = get_db()
    now = utcnow()
    tenant_id = payload["tenant_id"]
    base_code = _normalize_group_code(payload["name"])
    code = await _next_available_group_code(base_code, tenant_id)
    doc = {
        # Phase 1 dual-write: canonical tenant_id + legacy tenant_id (same value).
        "tenant_id": tenant_id,
        "name": payload["name"],
        "code": code,
        "description": payload.get("description") or "",
        "status": payload.get("status") or "active",
        "created_at": now,
        "updated_at": now,
    }
    result = await db[GROUP_COLLECTION].insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


def _update_filter(identity, payload, fields):
    # mogo：主键统一 32-hex 字符串、租户字段为 tenant_id。
    query = {"_id": to_backend_id(identity), "tenant_id": payload["tenant_id"]}
    if "access_revision" in fields:
        revision = fields["access_revision"] - 1
        query["access_revision"] = revision if revision else {"$in": [None, 0]}
    return query


async def update_account_group(group_id: str, payload: dict) -> bool:
    db = get_db()
    result = await db[GROUP_COLLECTION].update_one(
        {"_id": to_backend_id(group_id), "tenant_id": payload["tenant_id"]},
        {
            "$set": {
                "name": payload["name"],
                "description": payload.get("description") or "",
                "status": payload.get("status") or "active",
                "updated_at": utcnow(),
            }
        },
    )
    return result.matched_count > 0


async def delete_account_group(group_id: str, tenant_id: str) -> bool:
    db = get_db()
    group = await db[GROUP_COLLECTION].find_one({"_id": to_backend_id(group_id), "tenant_id": tenant_id})
    if group is None:
        return False
    in_use_count = await db[ACCOUNT_COLLECTION].count_documents({"group_code": group["code"], "tenant_id": tenant_id})
    if in_use_count > 0:
        raise ValueError("账号组下仍有账号，无法删除")
    result = await db[GROUP_COLLECTION].delete_one({"_id": to_backend_id(group_id), "tenant_id": tenant_id})
    return result.deleted_count > 0


async def count_accounts_by_group_code(group_code: str, tenant_id: str) -> int:
    db = get_db()
    filter_q = sanitize_query_filter({"group_code": group_code, "tenant_id": tenant_id})
    return await db[ACCOUNT_COLLECTION].count_documents(filter_q)


async def list_accounts(tenant_id: str) -> list[dict]:
    db = get_db()
    filter_q = sanitize_query_filter({"tenant_id": tenant_id})
    cursor = db[ACCOUNT_COLLECTION].find(filter_q).sort(
        [("is_protected", -1), ("created_at", -1), ("updated_at", -1)]
    )
    return await cursor.to_list(length=1000)


async def find_account_by_username(username: str, tenant_id: str) -> dict | None:
    db = get_db()
    filter_q = sanitize_query_filter({"username": username, "tenant_id": tenant_id})
    return await db[ACCOUNT_COLLECTION].find_one(filter_q)


async def find_account_by_username_any_main(username: str) -> dict | None:
    db = get_db()
    filter_q = sanitize_query_filter({"username": username})
    rows = await db[ACCOUNT_COLLECTION].find(filter_q).limit(2).to_list(length=2)
    if len(rows) == 1:
        return rows[0]
    return None


async def list_accounts_by_username(username: str) -> list[dict]:
    db = get_db()
    filter_q = sanitize_query_filter({"username": username})
    cursor = db[ACCOUNT_COLLECTION].find(filter_q).sort([("updated_at", -1)])
    return await cursor.to_list(length=100)


async def find_account_by_id(account_id: str, tenant_id: str) -> dict | None:
    db = get_db()
    filter_q = sanitize_query_filter({"_id": to_backend_id(account_id), "tenant_id": tenant_id})
    return await db[ACCOUNT_COLLECTION].find_one(filter_q)



RESERVED_PLATFORM_ROLE_NAMES = frozenset({
    "平台管理员",
    "平台超级管理员",
    "超级管理员",
    "platform_admin",
    "full_access_admin",
})


def assert_tenant_role_name(role_name: str) -> None:
    if role_name.strip() in RESERVED_PLATFORM_ROLE_NAMES:
        raise ValueError("reserved_platform_role_forbidden")


async def create_account(payload: dict) -> dict:
    assert_tenant_role_name(str(payload["role_name"]))
    db = get_db()
    now = utcnow()
    password_hash, password_salt = hash_password(payload.get("password") or "")
    doc = {
        **payload.get("_product_fields", {}),
        # Phase 1 dual-write: canonical tenant_id + legacy tenant_id (same value).
        "tenant_id": payload["tenant_id"],
        "username": payload["username"],
        "display_name": payload["display_name"],
        "email": payload.get("email") or "",
        "phone": payload.get("phone") or "",
        "group_code": payload["group_code"],
        "role_name": payload["role_name"],
        "status": payload.get("status") or "active",
        "password_hash": password_hash,
        "password_salt": password_salt,
        "is_protected": bool(payload.get("is_protected", False)),
        "last_login_at": None,
        "created_at": now,
        "updated_at": now,
    }
    result = await db[ACCOUNT_COLLECTION].insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


async def update_account(account_id: str, payload: dict) -> bool:
    assert_tenant_role_name(str(payload["role_name"]))
    db = get_db()
    fields = payload.get("_product_fields", {})
    result = await db[ACCOUNT_COLLECTION].update_one(
        _update_filter(account_id, payload, fields),
        {
            "$set": {
                **fields,
                "display_name": payload["display_name"],
                "email": payload.get("email") or "",
                "phone": payload.get("phone") or "",
                "group_code": payload["group_code"],
                "role_name": payload["role_name"],
                "status": payload.get("status") or "active",
                "updated_at": utcnow(),
            }
        },
    )
    return result.matched_count > 0


async def delete_account(account_id: str, tenant_id: str) -> bool:
    db = get_db()
    account = await db[ACCOUNT_COLLECTION].find_one({"_id": to_backend_id(account_id), "tenant_id": tenant_id})
    if account is None:
        return False
    if bool(account.get("is_protected", False)):
        raise ValueError("系统内置账号不可删除")
    result = await db[ACCOUNT_COLLECTION].delete_one({"_id": to_backend_id(account_id), "tenant_id": tenant_id})
    return result.deleted_count > 0


async def touch_account_last_login(username: str, tenant_id: str) -> None:
    db = get_db()
    now = utcnow()
    await db[ACCOUNT_COLLECTION].update_one(
        {"username": username, "tenant_id": tenant_id},
        {"$set": {"last_login_at": now, "updated_at": now}},
    )


async def set_account_password(
    username: str,
    password: str,
    tenant_id: str,
    *,
    must_change_password: bool | None = None,
) -> None:
    """重置/修改口令。

    Args:
        must_change_password: 022 FR-13（T021）——由口令重置路径传入 ``True``
            时，账号下次登录必须强制改密；由用户自助改密路径传入 ``False``
            以清除标记。``None`` 表示不改动该字段（保持原值）。
    """
    db = get_db()
    now = utcnow()
    password_hash, password_salt = hash_password(password)
    fields: dict = {
        "password_hash": password_hash,
        "password_salt": password_salt,
        "updated_at": now,
    }
    if must_change_password is not None:
        fields["must_change_password"] = bool(must_change_password)
    await db[ACCOUNT_COLLECTION].update_one(
        {"username": username, "tenant_id": tenant_id},
        {"$set": fields},
    )


async def update_account_profile(username: str, tenant_id: str, payload: dict) -> dict | None:
    db = get_db()
    now = utcnow()
    result = await db[ACCOUNT_COLLECTION].find_one_and_update(
        {"username": username, "tenant_id": tenant_id},
        {
            "$set": {
                "display_name": payload["display_name"],
                "email": payload.get("email") or "",
                "phone": payload.get("phone") or "",
                "updated_at": now,
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    return result


async def update_account_avatar(username: str, tenant_id: str, avatar_url: str) -> dict | None:
    db = get_db()
    now = utcnow()
    result = await db[ACCOUNT_COLLECTION].find_one_and_update(
        {"username": username, "tenant_id": tenant_id},
        {
            "$set": {
                "avatar_url": avatar_url,
                "avatar_updated_at": now,
                "updated_at": now,
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    return result


async def ensure_group_exists(name: str, code: str, tenant_id: str, description: str = "") -> None:
    db = get_db()
    now = utcnow()
    await db[GROUP_COLLECTION].update_one(
        {"code": code, "tenant_id": tenant_id},
        {
            "$setOnInsert": {
                "tenant_id": tenant_id,
                "name": name,
                "code": code,
                "description": description,
                "status": "active",
                "created_at": now,
            },
            "$set": {"updated_at": now},
        },
        upsert=True,
    )


async def ensure_bootstrap_account(
    tenant_id: str,
    username: str,
    password: str,
    display_name: str,
    role_name: str,
    org_name: str,
    group_code: str,
) -> None:
    db = get_db()
    now = utcnow()
    existing = await db[ACCOUNT_COLLECTION].find_one({"username": username, "tenant_id": tenant_id})
    if existing is None:
        password_hash, password_salt = hash_password(password)
        await db[ACCOUNT_COLLECTION].insert_one(
            {
                "tenant_id": tenant_id,
                "username": username,
                "display_name": display_name,
                "email": "",
                "phone": "",
                "group_code": group_code,
                "role_name": role_name,
                "org_name": org_name,
                "status": "active",
                "is_protected": True,
                "is_system_operator": True,
                "password_hash": password_hash,
                "password_salt": password_salt,
                "last_login_at": None,
                "created_at": now,
                "updated_at": now,
            }
        )
        return
    update_doc: dict[str, object] = {
        "display_name": display_name,
        "group_code": existing.get("group_code") or group_code,
        "role_name": role_name,
        "org_name": org_name,
        "status": "active",
        "is_protected": True,
        "is_system_operator": True,
        "updated_at": now,
    }
    if not existing.get("password_hash") or not existing.get("password_salt"):
        password_hash, password_salt = hash_password(password)
        update_doc["password_hash"] = password_hash
        update_doc["password_salt"] = password_salt
    await db[ACCOUNT_COLLECTION].update_one(
        {"username": username, "tenant_id": tenant_id},
        {"$set": update_doc},
    )


async def count_accounts(tenant_id: str) -> int:
    db = get_db()
    return await db[ACCOUNT_COLLECTION].count_documents({"tenant_id": tenant_id})


def _normalize_group_code(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", name.strip().lower()).strip("_")
    return cleaned or "group"


async def _next_available_group_code(base_code: str, tenant_id: str) -> str:
    code = base_code
    suffix = 1
    while await find_group_by_code(code, tenant_id):
        suffix += 1
        code = f"{base_code}_{suffix}"
    return code
