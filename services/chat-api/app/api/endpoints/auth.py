from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import logging
import secrets
import time
import uuid
from typing import Any, Optional

from app.core.ids import is_valid_backend_id, to_backend_id

from fastapi import APIRouter, File, Header, HTTPException, Request, UploadFile
from pymongo.errors import DuplicateKeyError
from app.security.service_token import ServiceTokenHeader
from pydantic import BaseModel, Field, ConfigDict

from app.core.config import get_settings
from app.core.token_claims import (
    ADMIN_SSO_TICKET_AUDIENCE,
    ADMIN_SSO_TICKET_ISSUER,
    ADMIN_SSO_TICKET_TYPE,
)
from app.core.db import get_db
from app.core.end_user_auth import build_session_token, hash_password, parse_and_verify_session_token, verify_password
# 022 FR-1（T009）：注册链路统一口令策略（与 admin-api 共用同一套模块）
from app.security.password_policy import (
    MIN_CLASSES,
    MIN_PASSWORD_LENGTH,
    validate_password as validate_password_policy,
)
from app.core.tenant import DEFAULT_TENANT_ID, add_tenant_scope, resolve_tenant_id
from app.utils.oss_uploader import ObjectStorageClient
from app.utils.uploads import read_upload_with_limit
from app.governance.position_policy import MongoEmployeePolicyResolver
from app.services.end_user_tenant_access import (
    is_tenant_selectable,
    load_tenant_candidates,
    resolve_space_type,
    selectable_tenant_ids,
)
from app.services.end_user_session import resolve_session_user as _resolve_session_user
# 029：门户 SSO 接收方——一次性票据签发/验签/幂等消费。
from app.core.portal_sso import (
    PortalTicketInvalid,
    create_portal_ticket,
    mark_ticket_exchanged,
    verify_portal_ticket,
)
from app.api.principal import _identity_tenant
from app.security.gatekeeper import (
    GatekeeperDenied,
    SCOPE_PORTAL_ISSUE_TICKET,
    build_issuer_from_env,
    verify_service_call,
)
from app.services.client_telemetry import current_session_client_fields
from app.product.extensions import get_product_extension
from app.services.initial_password import SSO_SOURCES, password_allowed
from .account_password import router as account_password_router

router = APIRouter()
logger = logging.getLogger(__name__)

# 029：调用 portal-ticket 的外部服务身份（门户）。其服务令牌密钥经
# ServiceCredentialVault.from_env 读取环境变量 MOGO_PORTAL_TOKEN（前缀 MOGO）。
EXPECTED_PORTAL_SERVICE_ID = "portal"

_LOGIN_RATE_WINDOW_SECONDS = 300
_LOGIN_MAX_FAILURES = 5
_REGISTER_RATE_WINDOW_SECONDS = 300
_REGISTER_MAX_ATTEMPTS = 10
_auth_attempts: dict[str, list[float]] = {}
_AUTH_ATTEMPTS_MAX_KEYS = 10000


def _auth_client_ip(request: Request) -> str:
    direct_ip = request.client.host if request.client else "unknown"
    if direct_ip in ("127.0.0.1", "::1"):
        real_ip = request.headers.get("x-real-ip", "").strip()
        if real_ip:
            return real_ip
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            # The rightmost hop is the address appended by our own proxy;
            # earlier entries are client-supplied and spoofable.
            trusted_ip = forwarded.split(",")[-1].strip()
            if trusted_ip:
                return trusted_ip
    return direct_ip


def _auth_rate_limit_guard(key: str, *, limit: int, window: float, message: str) -> None:
    # shortcut: per-process counter; move to shared Redis storage if chat-api runs multiple workers
    now = time.time()
    recent = [ts for ts in _auth_attempts.get(key, []) if now - ts < window]
    _auth_attempts[key] = recent
    if len(_auth_attempts) > _AUTH_ATTEMPTS_MAX_KEYS:
        _auth_rate_limit_prune(now, window)
    if len(recent) >= limit:
        raise HTTPException(status_code=429, detail=message)


def _auth_rate_limit_prune(now: float, window: float) -> None:
    """清理过期 key；仍然超限时按最后一次尝试时间淘汰最旧 key，保证硬上限。"""
    for stale in [k for k, v in _auth_attempts.items() if not v or now - v[-1] >= window]:
        _auth_attempts.pop(stale, None)
    overflow = len(_auth_attempts) - _AUTH_ATTEMPTS_MAX_KEYS
    if overflow > 0:
        oldest = sorted(
            _auth_attempts,
            key=lambda k: _auth_attempts[k][-1] if _auth_attempts[k] else 0.0,
        )[:overflow]
        for stale in oldest:
            _auth_attempts.pop(stale, None)


def _auth_rate_limit_record(key: str, *, window: float) -> None:
    now = time.time()
    recent = [ts for ts in _auth_attempts.get(key, []) if now - ts < window]
    recent.append(now)
    _auth_attempts[key] = recent
    if len(_auth_attempts) > _AUTH_ATTEMPTS_MAX_KEYS:
        _auth_rate_limit_prune(now, window)


def _auth_rate_limit_reset(key: str) -> None:
    _auth_attempts.pop(key, None)

USER_COLLECTION = "end_users"
USER_SESSION_COLLECTION = "end_user_sessions"
LOGIN_CHALLENGE_COLLECTION = "end_user_login_challenges"
ADMIN_ACCOUNT_COLLECTION = "admin_accounts"
ADMIN_SESSION_COLLECTION = "admin_sessions"
USER_INVITE_COLLECTION = "user_invites"
USER_ORG_REL_COLLECTION = "end_user_org_relations"
DEPARTMENT_COLLECTION = "org_units"
class ApiResponse(BaseModel):
    code: int = 0
    message: Optional[str] = None
    data: Optional[object] = None


def _t(request: Request, zh: str, en: str) -> str:
    lang = request.headers.get("accept-language", "")
    if "en" in lang.lower():
        return en
    return zh


async def _check_org_name_duplicate(org_name: str) -> bool:
    name = org_name.strip()
    if not name or name == "个人空间":
        return False
    db = get_db()
    existing = await db["organizations"].find_one({"org_name": name})
    return existing is not None


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)
    # Accept both snake_case ``tenant_id`` and camelCase ``tenantId`` keys.
    tenant_id: str = Field(default="", max_length=64, alias="tenantId")
    tenantId: str = Field(default="", max_length=64, alias="tenantId")

    model_config = {"populate_by_name": True}

    @property
    def effective_tenant_id(self) -> str:
        return (self.tenant_id or self.tenantId).strip()


class RegisterRequest(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=64, alias="tenantId")
    # T041：tenantId 与 tenant_id 的 alias 同为 "tenantId"，OpenAPI 的 required 会出现重复
    # 元素（uniqueItems 违规，openapi-spec-validator 报 INVALID）。本字段仅作兼容读取保留，
    # 因 alias 冲突实际永远为 None（JSON "tenantId" 已映射到 tenant_id），故设为 Optional 使
    # 其不再进入 required；必填校验仍由 tenant_id（required str）把关。
    tenantId: Optional[str] = Field(default=None, max_length=64, alias="tenantId")
    email: str = Field(min_length=3, max_length=320)
    # 022 FR-1（T009）：最小长度 12（原 8），与 password_policy 的 FR-1 基线一致。
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)
    nickname: str = Field(default="", max_length=64)
    departmentId: str = Field(default="", max_length=64)

    model_config = {"populate_by_name": True}

    @property
    def effective_tenant_id(self) -> str:
        return (self.tenant_id or self.tenantId).strip()


class SelectTenantRequest(BaseModel):
    challengeToken: str = Field(min_length=8, max_length=256)
    tenant_id: str = Field(min_length=1, max_length=64, alias="tenantId")
    # T041：tenantId 与 tenant_id 的 alias 同为 "tenantId"，OpenAPI 的 required 会出现重复
    # 元素（uniqueItems 违规，openapi-spec-validator 报 INVALID）。本字段仅作兼容读取保留，
    # 因 alias 冲突实际永远为 None（JSON "tenantId" 已映射到 tenant_id），故设为 Optional 使
    # 其不再进入 required；必填校验仍由 tenant_id（required str）把关。
    tenantId: Optional[str] = Field(default=None, max_length=64, alias="tenantId")

    model_config = {"populate_by_name": True}

    @property
    def effective_tenant_id(self) -> str:
        return (self.tenant_id or self.tenantId).strip()


class PortalTicketRequest(BaseModel):
    # 029：门户以服务身份请求为某 MOGO 终端用户签发一次性票据。
    # 匹配键为共享主键 end_users._id；不接受 email / login_name，杜绝 JIT。
    user_id: Optional[str] = Field(default=None, max_length=64, alias="userId")
    userId: Optional[str] = Field(default=None, max_length=64, alias="userId")
    tenant_id: Optional[str] = Field(default=None, max_length=64, alias="tenantId")
    tenantId: Optional[str] = Field(default=None, max_length=64, alias="tenantId")

    model_config = {"populate_by_name": True}

    @property
    def effective_user_id(self) -> str:
        return (self.user_id or self.userId or "").strip()

    @property
    def effective_tenant_id(self) -> str:
        return (self.tenant_id or self.tenantId or "").strip()


class PortalExchangeRequest(BaseModel):
    # 029：user-web 前端把票据放进请求体 POST 换票（票据绝不下落 URL）。
    portal_token: Optional[str] = Field(default=None, max_length=4096, alias="portalToken")
    portalToken: Optional[str] = Field(default=None, max_length=4096, alias="portalToken")

    model_config = {"populate_by_name": True}

    @property
    def effective_portal_token(self) -> str:
        return (self.portal_token or self.portalToken or "").strip()


class SwitchTenantRequest(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=64, alias="tenantId")
    # T041：tenantId 与 tenant_id 的 alias 同为 "tenantId"，OpenAPI 的 required 会出现重复
    # 元素（uniqueItems 违规，openapi-spec-validator 报 INVALID）。本字段仅作兼容读取保留，
    # 因 alias 冲突实际永远为 None（JSON "tenantId" 已映射到 tenant_id），故设为 Optional 使
    # 其不再进入 required；必填校验仍由 tenant_id（required str）把关。
    tenantId: Optional[str] = Field(default=None, max_length=64, alias="tenantId")

    model_config = {"populate_by_name": True}

    @property
    def effective_tenant_id(self) -> str:
        return (self.tenant_id or self.tenantId).strip()


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=1, max_length=64)


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _extract_token(authorization: str | None) -> str:
    raw = str(authorization or "").strip()
    if not raw.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="missing_bearer_token")
    token = raw[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="missing_bearer_token")
    return token


def _space_type_from_user(user: dict[str, Any]) -> str:
    return resolve_space_type(user)


def _is_valid_tenant_id(tenant_id: str) -> bool:
    value = str(tenant_id or "").strip()
    return bool(value) and value != DEFAULT_TENANT_ID


def _profile_from_user(
    user: dict[str, Any],
    tenant_id: str,
    tenant: dict[str, Any],
    available_tenants: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    avatar = str(user.get("avatar") or "").strip()
    avatar_object_path = str(user.get("avatar_object_path") or "").strip()
    if avatar_object_path:
        try:
            avatar = ObjectStorageClient().sign_url(avatar_object_path)
        except Exception as exc:
            logger.warning("[auth] avatar sign_url failed: %s", exc)
    return {
        "userId": str(user.get("_id") or ""),
        "name": str(user.get("name") or ""),
        "username": str(user.get("login_name") or user.get("password_login") or ""),
        "phone": str(user.get("mobile") or ""),
        "email": str(user.get("email") or ""),
        "avatar": avatar,
        "tenantId": resolve_tenant_id(tenant_id),
        "orgName": str(tenant.get("orgName") or user.get("org_name") or resolve_tenant_id(tenant_id)),
        "spaceType": str(tenant.get("spaceType") or _space_type_from_user(user)),
        "canAccessAdmin": bool(tenant.get("canAccessAdmin")),
        "edition": str(tenant.get("edition") or "cloud"),
        "billingEnabled": bool(tenant.get("billingEnabled", True)),
        "memberLimit": tenant.get("memberLimit"),
        "availableTenants": list(available_tenants or []),
    }


async def _profile_with_policy(user: dict[str, Any], tenant_id: str, available_tenants: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    tenant = (await load_tenant_candidates(get_db(), [user]))[0]
    normalized_tenants = [
        tenant if resolve_tenant_id(item.get("tenantId")) == resolve_tenant_id(tenant_id) else {**item, "canAccessAdmin": bool(item.get("canAccessAdmin"))}
        for item in list(available_tenants or [])
    ]
    if not any(resolve_tenant_id(item.get("tenantId")) == resolve_tenant_id(tenant_id) for item in normalized_tenants):
        normalized_tenants.append(tenant)
    profile = _profile_from_user(user, tenant_id, tenant, normalized_tenants)
    policy = await MongoEmployeePolicyResolver().resolve(resolve_tenant_id(tenant_id), str(user.get("_id") or ""))
    profile["agentPolicy"] = policy.public_snapshot()
    return profile


def _avatar_fields_from_user(user: dict[str, Any] | None) -> dict[str, str]:
    if not user:
        return {}
    avatar = str(user.get("avatar") or "").strip()
    avatar_object_path = str(user.get("avatar_object_path") or "").strip()
    fields: dict[str, str] = {}
    if avatar:
        fields["avatar"] = avatar
    if avatar_object_path:
        fields["avatar_object_path"] = avatar_object_path
    return fields


async def _backfill_missing_avatar(
    target_user: dict[str, Any],
    available_tenants: list[dict[str, Any]],
    preferred_source: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if _avatar_fields_from_user(target_user):
        return target_user

    source_fields = _avatar_fields_from_user(preferred_source)
    db = get_db()
    if not source_fields:
        target_user_id = str(target_user.get("_id") or "")
        for candidate in available_tenants:
            candidate_user_id = str(candidate.get("userId") or "")
            if candidate_user_id == target_user_id or not is_valid_backend_id(candidate_user_id):
                continue
            candidate_user = await db[USER_COLLECTION].find_one(
                {"_id": to_backend_id(candidate_user_id), "status": "active"}
            )
            source_fields = _avatar_fields_from_user(candidate_user)
            if source_fields:
                break

    if not source_fields:
        return target_user

    missing_avatar_filter = {
        "_id": target_user["_id"],
        "$and": [
            {"$or": [{"avatar": {"$exists": False}}, {"avatar": ""}, {"avatar": None}]},
            {
                "$or": [
                    {"avatar_object_path": {"$exists": False}},
                    {"avatar_object_path": ""},
                    {"avatar_object_path": None},
                ]
            },
        ],
    }
    result = await db[USER_COLLECTION].update_one(
        missing_avatar_filter,
        {"$set": {**source_fields, "updated_at": _now()}},
    )
    if result.modified_count:
        target_user.update(source_fields)
    return target_user


async def _find_verified_users(username: str, password: str, preferred_tenant_id: str | None) -> list[dict[str, Any]]:
    db = get_db()
    identity = str(username or "").strip()
    query: dict[str, Any] = {
        "status": "active",
        "$or": [
            {"login_name": identity},
            {"password_login": identity.lower()},
            {"email": identity.lower()},
        ],
    }
    if preferred_tenant_id:
        query = add_tenant_scope(query, preferred_tenant_id)
    rows = await db[USER_COLLECTION].find(query).to_list(length=200)
    matched: list[dict[str, Any]] = []
    for row in rows:
        # 自助注册账号带 email_verified=False，不能作为已验证登录身份；
        # 存量/后台开通的账号还没有这个字段，按 legacy 可信处理。
        if row.get("email_verified") is False:
            continue
        password_hash = str(row.get("password_hash") or "")
        password_salt = str(row.get("password_salt") or "")
        if not password_hash or not password_salt:
            continue
        if verify_password(password, password_hash, password_salt):
            if row.get("source") in SSO_SOURCES and not await password_allowed(db, row["tenant_id"]):
                continue
            matched.append(row)
    return matched


async def _create_session(
    user_doc: dict[str, Any], available_tenants: list[dict[str, Any]], *, sso_connector_id: str = "",
) -> dict[str, Any]:
    db = get_db()
    settings = get_settings()
    ttl_seconds = max(300, int(settings.END_USER_AUTH_TOKEN_TTL_SECONDS))
    now = _now()
    token_id = secrets.token_urlsafe(24)
    token = build_session_token(settings.END_USER_AUTH_SECRET, token_id)
    expires_at = now + timedelta(seconds=ttl_seconds)
    tenant_id = resolve_tenant_id(user_doc.get("tenant_id"))
    # Phase 1 dual-write: persist both keys (tenant_id is canonical going forward).
    await db[USER_SESSION_COLLECTION].insert_one(
        {
            "token_id": token_id,
            **({"sso_connector_id": sso_connector_id} if sso_connector_id else {}),
            **current_session_client_fields(),
            "user_id": str(user_doc["_id"]),
            "username": str(user_doc.get("login_name") or ""),
            "tenant_id": tenant_id,
            "available_tenants": available_tenants,
            "status": "active",
            "created_at": now,
            "updated_at": now,
            "last_seen_at": now,
            "expires_at": expires_at,
        }
    )
    await db[USER_COLLECTION].update_one(
        {"_id": user_doc["_id"]},
        {"$set": {"last_login_at": now, "updated_at": now}},
    )
    return {
        "token": token,
        "profile": await _profile_with_policy(user_doc, tenant_id, available_tenants),
        "expiresAt": expires_at.isoformat(),
    }


async def _create_login_challenge(username: str, candidates: list[dict[str, Any]]) -> dict[str, Any]:
    db = get_db()
    now = _now()
    challenge_token = secrets.token_urlsafe(28)
    expires_at = now + timedelta(minutes=5)
    await db[LOGIN_CHALLENGE_COLLECTION].insert_one(
        {
            "challenge_token": challenge_token,
            "username": username,
            "candidates": candidates,
            "status": "active",
            "created_at": now,
            "updated_at": now,
            "expires_at": expires_at,
        }
    )
    return {"challengeToken": challenge_token, "candidates": candidates, "expiresAt": expires_at.isoformat()}


@router.post("/auth/login", response_model=ApiResponse)
async def login(payload: LoginRequest, request: Request) -> ApiResponse:
    username = payload.username.strip()
    # 限流键按「来源 IP + 账号」隔离：NAT 出口不连带锁住其他账号，
    # 也不能用一个账号的成功登录清掉另一个账号的失败计数。
    rate_key = f"login:{_auth_client_ip(request)}:{username.lower()}"
    _auth_rate_limit_guard(
        rate_key,
        limit=_LOGIN_MAX_FAILURES,
        window=_LOGIN_RATE_WINDOW_SECONDS,
        message="登录尝试过于频繁，请 5 分钟后重试",
    )
    db = get_db()
    setup_state = await db["system_bootstrap"].find_one({"_id": "singleton"}, {"completed": 1})
    if not setup_state or not bool(setup_state.get("completed")):
        return ApiResponse(code=1, message="系统尚未完成初始化，请先在管理后台执行 Setup")

    preferred_tenant_id = payload.effective_tenant_id
    preferred_tenant_id = resolve_tenant_id(preferred_tenant_id) if preferred_tenant_id else None
    matched_users = await _find_verified_users(username=username, password=payload.password, preferred_tenant_id=preferred_tenant_id)
    if not matched_users and preferred_tenant_id:
        matched_users = await _find_verified_users(username=username, password=payload.password, preferred_tenant_id=None)
    if not matched_users:
        _auth_rate_limit_record(rate_key, window=_LOGIN_RATE_WINDOW_SECONDS)
        return ApiResponse(code=1, message="用户名或密码错误")

    # End-user runtime does not accept fallback tenant id "default".
    matched_users = [item for item in matched_users if _is_valid_tenant_id(resolve_tenant_id(item.get("tenant_id")))]
    if not matched_users:
        return ApiResponse(code=1, message="当前账号未绑定有效组织，请联系管理员配置租户ID")

    candidates = await load_tenant_candidates(db, matched_users)
    if len(candidates) > 1 and not preferred_tenant_id:
        challenge = await _create_login_challenge(username=username, candidates=candidates)
        return ApiResponse(
            code=1001,
            message="请选择要进入的组织",
            data={
                "requiresTenantSelection": True,
                "challengeToken": challenge["challengeToken"],
                "candidates": challenge["candidates"],
                "expiresAt": challenge["expiresAt"],
            },
        )

    tenant_id = preferred_tenant_id or candidates[0]["tenantId"]
    if not _is_valid_tenant_id(tenant_id):
        return ApiResponse(code=1, message="组织ID无效，请联系管理员配置租户ID")
    target = next((item for item in matched_users if resolve_tenant_id(item.get("tenant_id")) == tenant_id), matched_users[0])
    session_payload = await _create_session(target, candidates)
    return ApiResponse(code=0, data=session_payload)


@router.get("/auth/registerable-tenants", response_model=ApiResponse)
async def registerable_tenants(request: Request) -> ApiResponse:
    """List the enterprise tenants a self-service registrant may join.

    Only ``active`` tenants (FR-024 registry) that resolve to the ``enterprise``
    space type are returned; personal spaces are excluded so registrants can
    only join an organization, never open their own personal tenant.
    """
    db = get_db()
    # Fetch every selectable tenant, then filter out personal spaces.
    all_tenant_ids = [
        str(doc.get("tenant_id") or "")
        async for doc in db["tenants"].find({"status": "active"}, {"tenant_id": 1})
    ]
    selectable_ids = await selectable_tenant_ids(db, all_tenant_ids)
    orgs = await db["organizations"].find(
        {"tenant_id": {"$in": list(selectable_ids)}},
        {"tenant_id": 1, "org_name": 1},
    ).to_list(length=200)
    tenants = []
    for org in orgs:
        tenant_id = str(org.get("tenant_id") or "")
        fake_user = {"org_name": org.get("org_name") or "", "tenant_id": tenant_id}
        if resolve_space_type(fake_user) != "enterprise":
            continue
        tenants.append({
            "tenantId": tenant_id,
            "orgName": str(org.get("org_name") or tenant_id),
        })
    tenants.sort(key=lambda item: item["orgName"])
    return ApiResponse(code=0, data={"tenants": tenants})


@router.get("/auth/registerable-departments", response_model=ApiResponse)
async def registerable_departments(
    request: Request,
    tenantId: str = "",
) -> ApiResponse:
    """List the departments a registrant may join under the tenant id.

    Reuses the org_units collection (the same data the admin user manager
    edits). Only ``active`` departments of that tenant are returned so the
    registration dropdown stays aligned with the admin side.
    """
    db = get_db()
    tenant_id = resolve_tenant_id(tenantId)
    if not _is_valid_tenant_id(tenant_id):
        return ApiResponse(code=400, message="请选择有效的组织")
    if not await is_tenant_selectable(db, tenant_id):
        return ApiResponse(code=400, message="该组织当前不可注册，请联系管理员")
    departments = await db[DEPARTMENT_COLLECTION].find(
        {"tenant_id": tenant_id, "status": "active"},
        {"_id": 1, "name": 1, "parent_id": 1, "code": 1, "path_ids": 1},
    ).to_list(length=500)
    departments = [
        {
            "id": str(dept.get("_id")),
            "name": str(dept.get("name") or ""),
            "parentId": str(dept.get("parent_id") or "") if dept.get("parent_id") else "",
            "code": str(dept.get("code") or ""),
            "depth": len(dept.get("path_ids") or []),
        }
        for dept in departments
    ]
    departments.sort(key=lambda item: (item["depth"], item["name"]))
    return ApiResponse(code=0, data={"departments": departments})


@router.post("/auth/register", response_model=ApiResponse)
async def register(payload: RegisterRequest, request: Request) -> ApiResponse:
    """Self-service registration: create an end-user under an enterprise tenant.

    Mode A (MVP): the account is created ``active`` and signed in immediately,
    reusing the same end_users schema and session flow as /auth/login. No
    personal tenant is created and admin-api employee provisioning is untouched.
    """
    rate_key = f"register:{_auth_client_ip(request)}"
    _auth_rate_limit_guard(
        rate_key,
        limit=_REGISTER_MAX_ATTEMPTS,
        window=_REGISTER_RATE_WINDOW_SECONDS,
        message="注册请求过于频繁，请稍后再试",
    )
    _auth_rate_limit_record(rate_key, window=_REGISTER_RATE_WINDOW_SECONDS)
    db = get_db()
    setup_state = await db["system_bootstrap"].find_one({"_id": "singleton"}, {"completed": 1})
    if not setup_state or not bool(setup_state.get("completed")):
        return ApiResponse(code=503, message="系统尚未完成初始化，请先在管理后台执行 Setup")

    tenant_id = resolve_tenant_id(payload.effective_tenant_id)
    if not _is_valid_tenant_id(tenant_id):
        return ApiResponse(code=400, message="请选择有效的组织")
    if not await is_tenant_selectable(db, tenant_id):
        return ApiResponse(code=400, message="该组织当前不可注册，请联系管理员")

    org = await db["organizations"].find_one({"tenant_id": tenant_id}, {"org_name": 1})
    if org is None or resolve_space_type({"org_name": org.get("org_name") or "", "tenant_id": tenant_id}) != "enterprise":
        return ApiResponse(code=400, message="该组织不可注册，请联系管理员")

    email = str(payload.email or "").strip().lower()
    if "@" not in email or len(email) < 3:
        return ApiResponse(code=400, message="请输入有效的邮箱地址")
    password = str(payload.password or "")
    # 022 FR-1（T009）：口令策略统一收敛到 security.password_policy（长度 ≥ 12、
    # 4 类中至少 3 类）。原实现仅要求 8 位 + 字母 + 数字，明显弱于规格基线。
    verdict = validate_password_policy(password)
    if verdict.is_rejected:
        return ApiResponse(
            code=400,
            message=f"密码不符合安全策略：{verdict.public_message()}（至少 {MIN_PASSWORD_LENGTH} 位，"
            f"大小写字母 / 数字 / 特殊字符中至少 {MIN_CLASSES} 类）",
        )

    existing = await db[USER_COLLECTION].find_one({
        "$and": [
            {"tenant_id": tenant_id},
            {"$or": [{"login_name": email}, {"email": email}]},
        ]
    })
    if existing:
        return ApiResponse(code=409, message="该邮箱在此组织下已注册，请直接登录")

    password_hash, password_salt = hash_password(password)
    now = _now()
    name = str(payload.nickname or "").strip() or email.split("@", 1)[0]
    user_doc: dict[str, Any] = {
        "tenant_id": tenant_id,
        "login_name": email,
        "email": email,
        "name": name,
        "org_name": str(org.get("org_name") or ""),
        "password_hash": password_hash,
        "password_salt": password_salt,
        "status": "active",
        "source": "self_register",
        "email_verified": False,
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = await db[USER_COLLECTION].insert_one(user_doc)
    except DuplicateKeyError:
        # check-then-act 竞态：并发注册同一邮箱时唯一索引兜底，返回与预检一致的 409。
        return ApiResponse(code=409, message="该邮箱在此组织下已注册，请直接登录")
    user_doc["_id"] = result.inserted_id

    # Resolve and assign the primary department (FR: registrants pick a
    # department, same field the admin user manager uses). An invalid or empty
    # department id gracefully falls back to the tenant root department.
    department_id = await _resolve_primary_department(tenant_id, payload.departmentId or None)
    await _assign_user_primary_department(tenant_id, str(user_doc["_id"]), department_id)

    available_tenants = await load_tenant_candidates(db, [user_doc])
    session_payload = await _create_session(user_doc, available_tenants)
    return ApiResponse(code=0, data=session_payload)


@router.post("/auth/login/select-tenant", response_model=ApiResponse)
async def select_tenant_login(payload: SelectTenantRequest) -> ApiResponse:
    db = get_db()
    now = _now()
    challenge = await db[LOGIN_CHALLENGE_COLLECTION].find_one(
        {"challenge_token": payload.challengeToken, "status": "active"}
    )
    if not challenge:
        return ApiResponse(code=1, message="登录挑战不存在或已失效")
    # MongoDB is read without tz_aware, so datetimes come back naive (UTC).
    # Normalise to aware UTC before comparing, matching quota_policy.py.
    challenge_expires_at = challenge.get("expires_at")
    if challenge_expires_at is not None:
        if isinstance(challenge_expires_at, str):
            challenge_expires_at = datetime.fromisoformat(challenge_expires_at)
        if challenge_expires_at.tzinfo is None:
            challenge_expires_at = challenge_expires_at.replace(tzinfo=timezone.utc)
        if challenge_expires_at < now:
            await db[LOGIN_CHALLENGE_COLLECTION].update_one(
                {"_id": challenge["_id"]},
                {"$set": {"status": "expired", "updated_at": now}},
            )
            return ApiResponse(code=1, message="登录挑战已过期")

    candidates = list(challenge.get("candidates") or [])
    selected_tenant_id = resolve_tenant_id(payload.effective_tenant_id)
    if not _is_valid_tenant_id(selected_tenant_id):
        return ApiResponse(code=1, message="组织ID无效")
    selected = next((item for item in candidates if resolve_tenant_id(item.get("tenantId")) == selected_tenant_id), None)
    if not selected:
        return ApiResponse(code=1, message="所选组织不可用")

    user_id = str(selected.get("userId") or "")
    if not is_valid_backend_id(user_id):
        return ApiResponse(code=1, message="用户数据异常")
    tenant_id = resolve_tenant_id(selected.get("tenantId"))
    if not _is_valid_tenant_id(tenant_id):
        return ApiResponse(code=1, message="组织ID无效")
    user_doc = await db[USER_COLLECTION].find_one(add_tenant_scope({"_id": to_backend_id(user_id), "status": "active"}, tenant_id))
    if not user_doc:
        return ApiResponse(code=1, message="用户不存在或已禁用")

    claimed = await db[LOGIN_CHALLENGE_COLLECTION].update_one(
        {"_id": challenge["_id"], "status": "active"},
        {"$set": {"status": "used", "updated_at": now}},
    )
    matched = getattr(claimed, "matched_count", None)
    if matched is None and isinstance(claimed, dict):
        matched = claimed.get("matched_count")
    if matched != 1:
        return ApiResponse(code=1, message="登录挑战不存在或已失效")
    session_payload = await _create_session(user_doc, candidates)
    return ApiResponse(code=0, data=session_payload)


@router.post("/auth/switch-tenant", response_model=ApiResponse)
async def switch_tenant(
    payload: SwitchTenantRequest,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    resolved = await _resolve_session_user(authorization)
    session_doc = resolved["session"]
    db = get_db()
    available_tenants = list(session_doc.get("available_tenants") or [])
    target_tenant_id = resolve_tenant_id(payload.effective_tenant_id)
    if not _is_valid_tenant_id(target_tenant_id):
        return ApiResponse(code=1, message="组织ID无效")
    target = next((item for item in available_tenants if resolve_tenant_id(item.get("tenantId")) == target_tenant_id), None)
    if not target:
        return ApiResponse(code=1, message="当前账号不可切换到该组织")
    # FR-024: ``available_tenants`` is a snapshot taken at login time, so a
    # tenant archived since then is still listed here — re-check live status.
    if not await is_tenant_selectable(db, target_tenant_id):
        return ApiResponse(code=1, message="该组织已停用，无法切换到该组织")
    user_id = str(target.get("userId") or "")
    if not is_valid_backend_id(user_id):
        return ApiResponse(code=1, message="用户数据异常")
    user_doc = await db[USER_COLLECTION].find_one(add_tenant_scope({"_id": to_backend_id(user_id), "status": "active"}, target_tenant_id))
    if not user_doc:
        return ApiResponse(code=1, message="组织内用户不存在或已禁用")
    user_doc = await _backfill_missing_avatar(
        user_doc,
        available_tenants,
        preferred_source=resolved["user"],
    )
    session_payload = await _create_session(user_doc, available_tenants)
    await db[USER_SESSION_COLLECTION].update_one(
        {"_id": session_doc["_id"]},
        {"$set": {"status": "switched", "updated_at": _now()}},
    )
    return ApiResponse(code=0, data=session_payload)


@router.get("/auth/me", response_model=ApiResponse)
async def me(authorization: str | None = Header(default=None)) -> ApiResponse:
    """读取当前登录用户资料。

    022 FR-15（T032 / QF-637）：GET 必须无副作用。原先这里会顺手刷新
    ``session.available_tenants``（惰性初始化），属于缓存写语义但字面上违反
    『GET 不修改任何状态』—— 重复 GET 会推进 ``updated_at``，代理/CDN 缓存
    与浏览器重放都可能产生非预期的数据变更。写入动作拆到
    :func:`refresh_tenant_snapshot`（``POST /auth/me/refresh-tenants``）。
    """
    resolved = await _resolve_session_user(authorization)
    stale_tenants = list(resolved["session"].get("available_tenants") or [])
    user = await _backfill_missing_avatar(resolved["user"], stale_tenants)
    available_tenants = await _load_available_tenants(str(user.get("login_name") or ""))
    return ApiResponse(code=0, data=await _profile_with_policy(user, _identity_tenant(resolved), available_tenants))


@router.post("/auth/me/refresh-tenants", response_model=ApiResponse)
async def refresh_tenant_snapshot(authorization: str | None = Header(default=None)) -> ApiResponse:
    """显式刷新当前会话的租户快照（022 FR-15 / T032）。

    从 ``GET /auth/me`` 拆出的写操作：重新计算 ``available_tenants`` 并写回
    会话文档。用 POST 显式声明"这次调用有副作用"，前端在需要刷新租户列表时
    主动调用，而不是每次读资料都附带写。
    """
    resolved = await _resolve_session_user(authorization)
    user = await _backfill_missing_avatar(
        resolved["user"], list(resolved["session"].get("available_tenants") or [])
    )
    available_tenants = await _load_available_tenants(str(user.get("login_name") or ""))
    await get_db()[USER_SESSION_COLLECTION].update_one(
        {"_id": resolved["session"]["_id"]},
        {"$set": {"available_tenants": available_tenants, "updated_at": _now()}},
    )
    return ApiResponse(code=0, data=await _profile_with_policy(user, _identity_tenant(resolved), available_tenants))


@router.patch("/auth/profile", response_model=ApiResponse)
async def update_profile(
    payload: ProfileUpdateRequest,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    resolved = await _resolve_session_user(authorization)
    current_user = resolved["user"]
    name = payload.name.strip()
    if not name:
        return ApiResponse(code=1, message="用户名称不能为空")
    db = get_db()
    now = _now()
    mobile = str(current_user.get("mobile") or "").strip()
    login_name = str(current_user.get("login_name") or "").strip()
    user_query: dict[str, Any] = {"mobile": mobile} if mobile else {"login_name": login_name}
    admin_query: dict[str, Any] = {"phone": mobile} if mobile else {"username": login_name}
    available_tenants = list(resolved["session"].get("available_tenants") or [])
    tenant_user_ids = {
        to_backend_id(str(item.get("userId")))
        for item in available_tenants
        if is_valid_backend_id(str(item.get("userId") or ""))
    }
    tenant_user_ids.add(current_user["_id"])
    await db[USER_COLLECTION].update_many(
        {**user_query, "_id": {"$in": list(tenant_user_ids)}, "status": "active"},
        {"$set": {"name": name, "updated_at": now}},
    )
    await db[ADMIN_ACCOUNT_COLLECTION].update_many(
        add_tenant_scope({**admin_query, "status": "active"}, _identity_tenant(resolved)),
        {"$set": {"display_name": name, "updated_at": now}},
    )
    refreshed = await db[USER_COLLECTION].find_one({"_id": current_user["_id"]})
    if not available_tenants:
        available_tenants = await _load_available_tenants(login_name)
    return ApiResponse(
        code=0,
        message="个人资料已更新",
        data=await _profile_with_policy(refreshed or current_user, _identity_tenant(resolved), available_tenants),
    )


@router.post("/auth/profile/avatar", response_model=ApiResponse)
async def upload_profile_avatar(
    file: UploadFile = File(...),
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    resolved = await _resolve_session_user(authorization)
    current_user = resolved["user"]
    content_type = str(file.content_type or "").lower()
    allowed_types = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }
    suffix = allowed_types.get(content_type)
    if not suffix:
        return ApiResponse(code=1, message="头像仅支持 JPG、PNG 或 WebP 图片")
    content = await read_upload_with_limit(file, max_bytes=3 * 1024 * 1024, label="Avatar")
    if not content:
        return ApiResponse(code=1, message="头像文件不能为空")
    valid_signature = (
        (content_type == "image/jpeg" and content.startswith(b"\xff\xd8\xff"))
        or (content_type == "image/png" and content.startswith(b"\x89PNG\r\n\x1a\n"))
        or (
            content_type == "image/webp"
            and len(content) >= 12
            and content[:4] == b"RIFF"
            and content[8:12] == b"WEBP"
        )
    )
    if not valid_signature:
        return ApiResponse(code=1, message="头像文件格式无效")

    uploader = ObjectStorageClient()
    user_id = str(current_user["_id"])
    avatar_url, object_path = uploader.upload_bytes_with_path(
        content,
        user_id=f"avatars/{user_id}",
        file_name=f"avatar_{uuid.uuid4().hex}{suffix}",
        content_type=content_type,
    )
    db = get_db()
    now = _now()
    login_name = str(current_user.get("login_name") or "").strip()
    available_tenants = list(resolved["session"].get("available_tenants") or [])
    tenant_user_ids = {
        to_backend_id(str(item.get("userId")))
        for item in available_tenants
        if is_valid_backend_id(str(item.get("userId") or ""))
    }
    tenant_user_ids.add(current_user["_id"])
    await db[USER_COLLECTION].update_many(
        {"_id": {"$in": list(tenant_user_ids)}, "status": "active"},
        {"$set": {"avatar": avatar_url, "avatar_object_path": object_path, "updated_at": now}},
    )
    refreshed = await db[USER_COLLECTION].find_one({"_id": current_user["_id"]})
    if not available_tenants:
        available_tenants = await _load_available_tenants(login_name)
    return ApiResponse(
        code=0,
        message="头像已更新",
        data=await _profile_with_policy(refreshed or current_user, _identity_tenant(resolved), available_tenants),
    )


@router.post("/auth/logout", response_model=ApiResponse)
async def logout(authorization: str | None = Header(default=None)) -> ApiResponse:
    db = get_db()
    settings = get_settings()
    token = _extract_token(authorization)
    token_id = parse_and_verify_session_token(settings.END_USER_AUTH_SECRET, token)
    if token_id:
        await db[USER_SESSION_COLLECTION].update_one(
            {"token_id": token_id},
            {"$set": {"status": "revoked", "updated_at": _now()}},
        )
    return ApiResponse(code=0, data={"success": True})


# 022 FR-14（T030 / QF-634）：SSO 票据是一次性换票凭证，窗口收敛到 60 秒。
ADMIN_SSO_TOKEN_TTL_SECONDS = 60


def _create_admin_token(subject: dict, secret: str, expires_in_seconds: int = ADMIN_SSO_TOKEN_TTL_SECONDS) -> tuple[str, int, str]:
    expires_at = int(time.time()) + expires_in_seconds
    session_id = str(uuid.uuid4())
    payload = {
        "sub": {
            **subject,
            "session_id": session_id,
        },
        "exp": expires_at,
        "typ": ADMIN_SSO_TICKET_TYPE,
        "iss": ADMIN_SSO_TICKET_ISSUER,
        "aud": ADMIN_SSO_TICKET_AUDIENCE,
    }
    encoded_payload = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).decode("utf-8").rstrip("=")
    
    signature = hmac.new(
        secret.encode("utf-8"),
        encoded_payload.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    encoded_signature = base64.urlsafe_b64encode(signature).decode("utf-8").rstrip("=")
    return f"{encoded_payload}.{encoded_signature}", expires_at, session_id


async def _load_available_tenants(username: str) -> list[dict[str, Any]]:
    db = get_db()
    rows = await db[USER_COLLECTION].find({"login_name": username, "status": "active"}).to_list(length=200)
    candidates = await load_tenant_candidates(db, rows)
    return [item for item in candidates if _is_valid_tenant_id(resolve_tenant_id(item.get("tenantId")))]


async def _ensure_root_department(tenant_id: str) -> str:
    db = get_db()
    now = _now()
    await db[DEPARTMENT_COLLECTION].update_one(
        {"tenant_id": tenant_id, "code": "root"},
        {
            "$setOnInsert": {
                "tenant_id": tenant_id,
                "name": "企业总部",
                "code": "root",
                "parent_id": None,
                "path_ids": [],
                "path_names": [],
                "status": "active",
                "source": "local",
                "source_dept_id": "",
                "created_at": now,
            },
            "$set": {"updated_at": now},
        },
        upsert=True,
    )
    root = await db[DEPARTMENT_COLLECTION].find_one({"tenant_id": tenant_id, "code": "root"})
    if not root:
        raise RuntimeError("组织根部门初始化失败")
    return str(root["_id"])


async def _resolve_primary_department(tenant_id: str, requested_department_id: str | None = None) -> str:
    db = get_db()
    if requested_department_id and is_valid_backend_id(str(requested_department_id)):
        department = await db[DEPARTMENT_COLLECTION].find_one(
            {
                "_id": to_backend_id(str(requested_department_id)),
                "tenant_id": tenant_id,
                "status": "active",
            }
        )
        if department:
            return str(department["_id"])
    return await _ensure_root_department(tenant_id)


async def _assign_user_primary_department(tenant_id: str, user_id: str, department_id: str) -> None:
    db = get_db()
    now = _now()
    await db[USER_COLLECTION].update_one(
        {"_id": to_backend_id(user_id), "tenant_id": tenant_id},
        {"$set": {"primary_org_id": department_id, "updated_at": now}},
    )
    await db[USER_ORG_REL_COLLECTION].delete_many({"tenant_id": tenant_id, "user_id": user_id})
    await db[USER_ORG_REL_COLLECTION].insert_one(
        {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "org_id": department_id,
            "is_primary": True,
            "created_at": now,
            "updated_at": now,
        }
    )


@router.get("/organizations/me", response_model=ApiResponse)
async def get_org_details(
    authorization: str | None = Header(default=None)
) -> ApiResponse:
    resolved = await _resolve_session_user(authorization)
    tenant_id = _identity_tenant(resolved)
    current_user = resolved["user"]
    
    db = get_db()
    from app.core.billing import get_or_create_organization
    org = await get_or_create_organization(tenant_id, default_org_name=current_user.get("org_name") or "个人空间", owner_id=str(current_user["_id"]))
    
    current_members = await db[USER_COLLECTION].count_documents({"tenant_id": tenant_id})
    from app.core.product_edition import product_edition_fields

    capabilities = product_edition_fields(org)
    total_points = int(org.get("total_points") or 0)
    used_points = int(org.get("used_points") or 0)
    
    data = {
        "tenantId": org.get("tenant_id"),
        "orgName": org.get("org_name"),
        "edition": capabilities["edition"],
        "tier": org.get("tier", "community"),
        "billingEnabled": capabilities["billingEnabled"],
        "userLimit": capabilities["memberLimit"],
        "currentMembersCount": current_members,
        "totalPoints": total_points,
        "usedPoints": used_points,
        "remainingPoints": max(0, total_points - used_points),
        "isOwnModel": bool(org.get("is_own_model", False)),
        "isOwner": str(org.get("owner_user_id")) == str(current_user["_id"]),
    }
    return ApiResponse(code=0, data=data)


# ---------------------------------------------------------------------------
# 029：门户 SSO 接收方（外部门户免二次登录进入 MOGO 用户工作台）
# ---------------------------------------------------------------------------
def _verify_portal_service_identity(service_token: str) -> None:
    """校验门户服务身份（scope ``portal.issue_ticket``），fail-closed。

    镜像 022 :func:`app.api.principal.require_api_principal` 的
    ``Header(alias=...)`` + :func:`verify_service_call` 模式，避免破坏 022 机制。
    门户**不**回退旧式静态共享密钥——未配置新式凭据即拒绝，保证 portal-ticket
    只能由持牌门户（服务身份 + 权限码）调用。
    """
    issuer = build_issuer_from_env(EXPECTED_PORTAL_SERVICE_ID)
    if issuer is None:
        raise HTTPException(status_code=401, detail="portal_service_not_configured")
    try:
        claim = verify_service_call(
            service_token,
            expected_service_id=EXPECTED_PORTAL_SERVICE_ID,
            issuer=issuer,
            required_scope=SCOPE_PORTAL_ISSUE_TICKET,
        )
    except GatekeeperDenied as exc:
        raise HTTPException(status_code=401, detail=str(exc.reason))
    if claim is None:
        raise HTTPException(status_code=401, detail="portal_service_not_authenticated")


async def _find_active_user_by_id(db: Any, user_id: str) -> Optional[dict]:
    """按共享主键 ``end_users._id`` 解析 active 终端用户（029，无 JIT）。

    非法主键一律视为未命中（fail-closed），绝不自动建号。阶段 2 全库归一后
    主键形态统一为 32-hex 字符串，经 :mod:`app.core.ids` 校验 / 归一；
    见 docs/id-unification-hex32-runbook.md。
    """
    if not is_valid_backend_id(user_id):
        return None
    return await db[USER_COLLECTION].find_one(
        {"_id": to_backend_id(user_id), "status": "active"}
    )


@router.post("/auth/portal-ticket", response_model=ApiResponse)
async def portal_ticket(
    payload: PortalTicketRequest,
    service_token: ServiceTokenHeader = "",
) -> ApiResponse:
    """门户 SSO 第一步：以服务身份为某 MOGO 终端用户签发一次性登录票据。

    门户（持牌外部服务）调用本端点，chat-api 校验服务身份后，按共享主键
    ``end_users._id`` 解析用户并签发一次性票据（TTL 60s，``PORTAL_SSO_SECRET`` 签名）。
    票据**绝不下落 URL**，由门户经前端 ``window.history.state`` 带进 user-web。
    匹配失败即拒绝（无 JIT）；单租户票据携带 ``tenant_id``，多租户只携带身份。
    """
    _verify_portal_service_identity(service_token)
    user_id = payload.effective_user_id
    if not user_id:
        raise HTTPException(status_code=400, detail="user_id is required")
    db = get_db()
    user_doc = await _find_active_user_by_id(db, user_id)
    if not user_doc:
        raise HTTPException(status_code=404, detail="user not found")
    candidates = await load_tenant_candidates(db, [user_doc])
    username = str(user_doc.get("login_name") or "")
    secret = get_settings().PORTAL_SSO_SECRET

    if len(candidates) > 1:
        # 多租户：票据只携带身份，不绑定租户；换票后走选租户挑战流。
        token, expires_at, session_id = create_portal_ticket(
            secret, user_id=user_id, username=username, tenant_id=""
        )
        await db[USER_SESSION_COLLECTION].insert_one(
            {
                "session_id": session_id,
                "user_id": user_id,
                "username": username,
                "status": "pending_exchange",
                "exchanged": False,
                "created_at": _now(),
                "updated_at": _now(),
            }
        )
        return ApiResponse(
            code=0,
            data={"token": token, "expiresAt": expires_at, "requiresTenantSelection": True},
        )

    tenant_id = resolve_tenant_id(candidates[0].get("tenantId")) if candidates else DEFAULT_TENANT_ID
    token, expires_at, session_id = create_portal_ticket(
        secret, user_id=user_id, username=username, tenant_id=tenant_id
    )
    await db[USER_SESSION_COLLECTION].insert_one(
        {
            "session_id": session_id,
            "user_id": user_id,
            "username": username,
            "tenant_id": tenant_id,
            "status": "active",
            "exchanged": False,
            "created_at": _now(),
            "updated_at": _now(),
        }
    )
    return ApiResponse(code=0, data={"token": token, "expiresAt": expires_at})


@router.post("/auth/portal-exchange", response_model=ApiResponse)
async def portal_exchange(payload: PortalExchangeRequest) -> ApiResponse:
    """门户 SSO 第二步：前端携一次性票据 POST 换票建会话。

    验签（fail-closed）→ 按 ``session_id`` accept-once（第二次 401）→ 解析用户 →
    单租户直建会话（复用 :func:`_create_session`）/ 多租户返回选租户挑战 / 跨租户拒绝。
    单租户返回 ``{token, profile, expiresAt}`` 与登录接口同构，前端
    :func:`handleLoginSuccess` 无需改动即可消费。
    """
    token = payload.effective_portal_token
    secret = get_settings().PORTAL_SSO_SECRET
    try:
        sub = verify_portal_ticket(secret, token)
    except PortalTicketInvalid:
        raise HTTPException(status_code=401, detail="invalid or expired portal ticket")

    if not await mark_ticket_exchanged(get_db(), str(sub["session_id"])):
        raise HTTPException(status_code=401, detail="portal ticket already used")

    db = get_db()
    user_doc = await _find_active_user_by_id(db, str(sub["user_id"]))
    if not user_doc:
        raise HTTPException(status_code=401, detail="user not found or inactive")

    candidates = await load_tenant_candidates(db, [user_doc])
    ticket_tenant = str(sub.get("tenant_id") or "")
    if ticket_tenant:
        candidate_tenants = {resolve_tenant_id(c.get("tenantId")) for c in candidates}
        if ticket_tenant not in candidate_tenants:
            raise HTTPException(status_code=401, detail="tenant mismatch")
        data = await _create_session(user_doc, candidates)
        return ApiResponse(code=0, data=data)

    # 多租户：返回选租户挑战，前端继续调用既有 POST /api/auth/login/select-tenant。
    challenge = await _create_login_challenge(str(user_doc.get("login_name") or ""), candidates)
    return ApiResponse(code=0, data={"requiresTenantSelection": True, **challenge})


@router.post("/auth/admin-sso", response_model=ApiResponse)
async def admin_sso(
    authorization: str | None = Header(default=None)
) -> ApiResponse:
    """
    单点登录（SSO）：为已登录的用户加密生成用于管理后台的 access token，
    并在 admin_sessions 中插入以允许后台免密登录。
    """
    resolved = await _resolve_session_user(authorization)
    current_user = resolved["user"]
    # 自助注册可以把管理员邮箱注册成同名终端用户；未完成邮箱验证的账号
    # 绝不允许换取管理端票据（存量账号无此字段，按 legacy 可信处理）。
    if current_user.get("email_verified") is False:
        return ApiResponse(code=1, message="您没有访问管理后台的权限")
    tenant_id = _identity_tenant(resolved)
    username = current_user["login_name"]
    db = get_db()
    tenant = (await load_tenant_candidates(db, [current_user]))[0]
    if tenant.get("spaceType") != "enterprise":
        return ApiResponse(code=1, message="个人空间没有管理后台")
    if not tenant.get("canAccessAdmin"):
        return ApiResponse(code=1, message="您没有访问管理后台的权限")

    # 1. 后台账号与用户端账号分离：SSO 只校验已有后台账号，不自动补建。
    # 绑定只认后台账号自己的 email 或显式 admin_user_id，绝不再按 login_name 匹配。
    explicit_admin_id = str(current_user.get("admin_user_id") or "").strip()
    admin_email = str(current_user.get("email") or "").strip().lower()
    admin_account = None
    if explicit_admin_id:
        if is_valid_backend_id(explicit_admin_id):
            admin_account = await db[ADMIN_ACCOUNT_COLLECTION].find_one(
                {"tenant_id": tenant_id, "_id": to_backend_id(explicit_admin_id)}
            )
    elif admin_email:
        admin_account = await db[ADMIN_ACCOUNT_COLLECTION].find_one(
            {"tenant_id": tenant_id, "email": admin_email}
        )
    if not admin_account or admin_account.get("status") != "active" or admin_account.get("group_code") == "member":
        return ApiResponse(code=1, message="您没有访问管理后台的权限")

    # 2. 生成 JWT token
    # 签名密钥：如果环境变量有配置则读，否则用默认开发值
    jwt_secret = get_settings().ASKAI_ADMIN_JWT_SECRET
    
    subject = {
        "username": username,
        "role_name": admin_account.get("role_name") or "平台超级管理员",
        "org_name": admin_account.get("org_name") or "个人空间",
        "tenant_id": tenant_id,
    }
    
    # 022 FR-14（T030）：票据只用于一次性 POST 换票，TTL 收敛到 60 秒。
    # 票据在 URL 里停留的时间被压到最低；过期即必须重新进入。
    token, expires_at, session_id = _create_admin_token(
        subject, jwt_secret, expires_in_seconds=ADMIN_SSO_TOKEN_TTL_SECONDS
    )
    # 票据只是一次性凭证，不在此预激活 admin session；实际会话由
    # admin-api 的 /auth/sso/exchange 验签后创建。
    return ApiResponse(
        code=0,
        message="单点登录凭证授权成功",
        data={
            "sso_token": token,
            "expiresAt": expires_at
        }
    )
