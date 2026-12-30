import hashlib
import json
import hmac
import logging
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field, ConfigDict

from app.api.deps import get_authenticated_admin
from app.api.time_utils import utc_iso
from app.core.config import settings
from app.core.token_claims import (
    ADMIN_ACCESS_TOKEN_TYPE,
    ADMIN_SSO_TICKET_AUDIENCE,
    ADMIN_SSO_TICKET_ISSUER,
    ADMIN_SSO_TICKET_TYPE,
    MFA_PENDING_TOKEN_AUDIENCE,
    MFA_PENDING_TOKEN_ISSUER,
    MFA_PENDING_TOKEN_TYPE,
    PORTAL_SSO_TICKET_TYPE,
)
from app.core.db import get_db
from app.core.security import (
    ABSOLUTE_TIMEOUT_SECONDS,
    IDLE_TIMEOUT_SECONDS,
    create_access_token,
    create_refresh_token,
    create_recovery_token,
    decode_access_token,
    decode_mfa_pending_token,
    decode_refresh_token,
    hash_recovery_token,
    mask_identifier,
    constant_time_equals,
    verify_password,
)
from app.core.tenant_identity import PLATFORM_TENANT_ID, is_reserved_tenant_id
from app.core.totp import compute_totp, generate_secret, totp_uri, verify_totp
from app.core.encryption import decrypt_secret, encrypt_secret, verify_and_decrypt
from app.core.rate_limiter import get_default_limiter
# 022 Phase 1: FR-1 口令策略 + FR-2/3/4 MFA 闸门组合层
from app.security import mfa_gate
from app.security.session_timeout import epoch_seconds
from app.security.password_policy import (
    MIN_CLASSES,
    MIN_PASSWORD_LENGTH,
    validate_password as validate_password_policy,
)
from app.repositories.org_user_repository import (
    find_account_by_username,
    list_accounts_by_username,
    set_account_password,
    touch_account_last_login,
    update_account_avatar,
    update_account_profile,
)
from app.repositories.admin_session_repository import create_session, revoke_session


logger = logging.getLogger(__name__)


class LoginRequest(BaseModel):
    username: str
    password: str
    tenantId: str = Field(default="", max_length=64)


class SelectTenantRequest(BaseModel):
    challengeToken: str = Field(min_length=12, max_length=160)
    tenantId: str = Field(min_length=1, max_length=64)


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=64)
    email: str = Field(default="", max_length=128)
    phone: str = Field(default="", max_length=32)


class PasswordChangeRequest(BaseModel):
    # 022 FR-1: 最小长度 12（原 10）。字符类别由 password_policy 统一判定。
    currentPassword: str = Field(min_length=1, max_length=128)
    newPassword: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)

    @staticmethod
    def validate_strength(password: str) -> str | None:
        """Return a human-readable reason if the password is too weak, else None.

        022 FR-1：策略收敛到 :mod:`app.security.password_policy`（长度 ≥ 12、
        4 类中至少 3 类、严格 ASCII 数字判定）。保留本静态方法是因为
        ``/password-reset`` 端点与既有测试都通过 ``PasswordChangeRequest.
        validate_strength`` 调用；实现已不再是本地正则。
        """
        verdict = validate_password_policy(password)
        if verdict.is_rejected:
            return verdict.public_message
        return None


router = APIRouter()


@router.get("/permissions")
async def permissions(user: dict = Depends(get_authenticated_admin)):
    # mogo：平台超管也要能读自己的访问画像（前端 BasicLayout 会统一拉取），
    # 因此与 auth.py 其它自助端点一致，用 get_authenticated_admin。
    from app.product.authorization import profile
    return profile(user)

LOGIN_CHALLENGE_COLLECTION = "admin_login_challenges"
AVATAR_CONTENT_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}

# QF-356: Redis-backed login rate limiter (per IP).
# Supports multi-instance deployment; falls back to in-memory if Redis is unreachable.
_LOGIN_FAIL_WINDOW_SECONDS = 300  # 5-minute sliding window
_LOGIN_MAX_FAILURES = 5  # max failures before lock


def _rate_limit_ip(request: Request, prefix: str) -> str:
    direct_ip = request.client.host if request.client else "unknown"
    # QF-358: only trust forwarding headers from loopback proxies.
    if direct_ip in ("127.0.0.1", "::1"):
        real_ip = request.headers.get("x-real-ip", "").strip()
        if real_ip:
            return f"{prefix}:{real_ip}"
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            # The rightmost hop is appended by our own proxy; earlier entries
            # are client-supplied and spoofable.
            trusted_ip = forwarded.split(",")[-1].strip()
            if trusted_ip:
                return f"{prefix}:{trusted_ip}"
    return f"{prefix}:{direct_ip}"


def _login_rate_limit_key(request: Request) -> str:
    return _rate_limit_ip(request, "login")


def _recovery_rate_limit_key(request: Request) -> str:
    return _rate_limit_ip(request, "password_recovery")


def _check_login_rate_limit(key: str) -> None:
    """Raise 429 if the key has too many recent failures."""
    limiter = get_default_limiter()
    if not limiter.check(key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="登录尝试过于频繁，请 5 分钟后重试",
        )


def _record_login_failure(key: str) -> None:
    """Record a failed login attempt."""
    limiter = get_default_limiter()
    limiter.record_failure(key)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: Any) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _digits_only(value: Any) -> str:
    return re.sub(r"\D", "", str(value or ""))


def _is_mobile_like(value: Any) -> bool:
    return bool(re.fullmatch(r"1[3-9]\d{9}", _digits_only(value)))


def _safe_display_name(user: dict[str, Any]) -> str:
    display_name = str(user.get("display_name") or "").strip()
    if not display_name:
        return ""
    display_digits = _digits_only(display_name)
    if _is_mobile_like(display_name) and display_digits in {
        _digits_only(user.get("username")),
        _digits_only(user.get("phone")),
    }:
        return ""
    return display_name


def _safe_path_part(value: Any, fallback: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9_.-]+", "-", str(value or "").strip()).strip(".-")
    return normalized[:80] or fallback


def _avatar_extension(content_type: str, filename: str) -> str:
    suffix = Path(filename or "").suffix.lower().lstrip(".")
    ext = AVATAR_CONTENT_TYPES.get(content_type.lower())
    if ext and suffix in {"", "jpg", "jpeg", "png", "webp"}:
        return ext
    if suffix == "jpeg":
        suffix = "jpg"
    if suffix in {"jpg", "png", "webp"} and content_type.lower() in AVATAR_CONTENT_TYPES:
        return suffix
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="头像仅支持 JPG、PNG、WebP")


def _validate_avatar_signature(data: bytes, ext: str) -> None:
    if ext == "jpg" and data.startswith(b"\xff\xd8\xff"):
        return
    if ext == "png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return
    if ext == "webp" and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="头像文件内容无效")


def _avatar_public_url(relative_path: str) -> str:
    return f"/static/{relative_path.strip('/')}"


def _profile_from_user(user: dict[str, Any], tenant_id: str) -> dict[str, object]:
    return {
        "name": _safe_display_name(user),
        "roleName": user.get("role_name") or "组织管理员",
        "orgName": user.get("org_name") or user.get("group_code") or "组织账户",
        # Account group (e.g. system_admin): the admin-web router uses it to gate
        # system-operator-only routes such as offline package management.
        "groupCode": user.get("group_code") or "",
        "username": user.get("username") or "",
        "email": user.get("email") or "",
        "phone": user.get("phone") or "",
        "avatarUrl": user.get("avatar_url") or "",
        "avatarUpdatedAt": utc_iso(user.get("avatar_updated_at")),
        "lastLoginAt": utc_iso(user.get("last_login_at")),
        "tenantId": tenant_id,
        "isSystemOperator": bool(user.get("is_protected") and user.get("is_system_operator")),
    }


def _candidate_from_user(user: dict[str, Any]) -> dict[str, object]:
    tenant_id = str(user.get("tenant_id") or "")
    return {
        "tenantId": tenant_id,
        "orgName": user.get("org_name") or user.get("group_code") or "组织账户",
        "roleName": user.get("role_name") or "组织管理员",
        "displayName": user.get("display_name") or user.get("username") or "",
        "username": user.get("username") or "",
    }


async def _create_login_challenge(username: str, candidates: list[dict[str, object]]) -> dict[str, object]:
    db = get_db()
    now = _now()
    token = secrets.token_urlsafe(32)
    expires_at = now + timedelta(minutes=5)
    await db[LOGIN_CHALLENGE_COLLECTION].insert_one(
        {
            "challenge_token": token,
            "username": username,
            "candidates": candidates,
            "status": "active",
            "created_at": now,
            "updated_at": now,
            "expires_at": expires_at,
        }
    )
    return {
        "requiresTenantSelection": True,
        "challengeToken": token,
        "candidates": candidates,
        "expiresAt": expires_at.isoformat(),
    }


#: 强制改密状态的兜底过期窗口（5h）：防止配置错误或管理员代设口令后
#: 用户长期无法联系运维而被永久锁死。
PASSWORD_CHANGE_REQUIRED_TTL_SECONDS = 5 * 3600


async def _assert_password_change_not_required(user: dict[str, Any]) -> None:
    """022 FR-13（T021）：口令被管理员重置后首次登录必须强制改密。

    在签发任何令牌之前拦截 —— 否则攻击者拿到一次性凭据完成重置后，
    还能用旧口令换取一个可用会话。

    兜底：标记写入超过 5h 后自动失效（fail-open），避免永久锁死；
    自助一次性凭据重置（``/recover/reset``）会主动清除标记。
    """
    if not user.get("must_change_password"):
        return

    set_at = user.get("must_change_password_set_at")
    if set_at is not None:
        try:
            set_ts = int(float(set_at))
        except (TypeError, ValueError):
            set_ts = 0
        if set_ts and int(time.time()) - set_ts > PASSWORD_CHANGE_REQUIRED_TTL_SECONDS:
            # 超过 5h：标记过期，放行但记录告警（配置异常，需人工排查）。
            logger.warning(
                "passwordChangeRequired expired after %ss for user %s",
                PASSWORD_CHANGE_REQUIRED_TTL_SECONDS,
                user.get("username"),
            )
            return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "passwordChangeRequired": True,
            "message": "口令已被重置，请修改口令后再登录",
            "username": str(user.get("username") or ""),
            "tenantId": str(user.get("tenant_id") or ""),
        },
    )


async def _issue_login_response(user: dict[str, Any], tenant_id: str, request: Request) -> dict[str, object]:
    """Issue the post-password-login response.

    022 FR-2（T011）：口令通过后先过 MFA 登录闸门 —— 高权限账号（平台管理员 /
    租户管理员）必须已绑定 MFA，否则阻断业务访问并提示先完成绑定；MFA 校验
    失败次数达到上限则锁定。闸门判定同时落 FR-23 审计事件。
    """
    await touch_account_last_login(user["username"], tenant_id)
    profile = _profile_from_user(user, tenant_id)

    # 022 FR-13（T021）：口令重置后首次登录必须强制改密（先于一切签发）。
    await _assert_password_change_not_required(user)

    # 022 FR-2: 高权限账号登录闸门（限流维度 = username + tenant_id + IP）
    gate = await mfa_gate.evaluate_login_gate(
        get_db(), user, client_ip=mfa_gate.client_ip_from_request(request)
    )
    if gate.action == mfa_gate.mp.DECISION_LOCKED:
        await mfa_gate.emit_mfa_audit(
            get_db(),
            tenant_id=tenant_id,
            actor_id=str(user.get("username") or ""),
            action=mfa_gate.AUDIT_MFA_LOCKED,
            decision=mfa_gate.DECISION_DENY,
            target_id=str(user.get("username") or ""),
            detail={
                "reason_code": gate.reason_code,
                "window_seconds": mfa_gate.mp.LOCKOUT_WINDOW_SECONDS,
                "attempts_remaining": gate.attempts_remaining,
            },
            client_ip=mfa_gate.client_ip_from_request(request),
        )
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail={
                "message": gate.message or "MFA 校验失败次数过多，账号已临时锁定",
                "reason": gate.reason_code,
                "lockedUntil": (gate.locked_until.isoformat() if gate.locked_until else None),
            },
        )
    if gate.action == mfa_gate.mp.DECISION_BIND_REQUIRED:
        # 高权限账号未绑定 MFA：不签发任何令牌，前端引导到 /mfa/setup。
        await mfa_gate.emit_mfa_audit(
            get_db(),
            tenant_id=tenant_id,
            actor_id=str(user.get("username") or ""),
            action=mfa_gate.AUDIT_MFA_BIND_REQUIRED,
            decision=mfa_gate.DECISION_DENY,
            target_id=str(user.get("username") or ""),
            detail={
                "reason_code": gate.reason_code,
                "attempts_remaining": gate.attempts_remaining,
            },
            client_ip=mfa_gate.client_ip_from_request(request),
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "mfaBindRequired": True,
                "message": gate.message or "该账号为高权限账号，必须先绑定 MFA",
                "reason": gate.reason_code,
                "attemptsRemaining": gate.attempts_remaining,
                "profile": profile,
            },
        )
    # QF-342~347: if MFA is enabled, issue a short-lived mfaToken instead of a full token.
    mfa_enabled = bool(user.get("mfa_enabled"))
    mfa_secret_hash = str(user.get("mfa_secret_hash") or "")
    if mfa_enabled and mfa_secret_hash:
        # The raw TOTP secret was consumed during setup; the mfaToken carries
        # the session info so /mfa/verify can check the code against the hash.
        # We cannot verify TOTP from the hash alone, so we store the raw secret
        # in a temporary field during the MFA setup flow.  For now, if we have
        # only the hash, we issue a "mfa_pending" token that the frontend must
        # complete via /mfa/verify.
        mfa_token, expires_at, session_id = create_access_token(
            {
                "username": user["username"],
                "tenant_id": tenant_id,
                "mfa_pending": True,
            },
            expires_in_seconds=300,  # 5-minute window for MFA completion
            token_type=MFA_PENDING_TOKEN_TYPE,
            issuer=MFA_PENDING_TOKEN_ISSUER,
            audience=MFA_PENDING_TOKEN_AUDIENCE,
        )
        return {
            "mfaRequired": True,
            "mfaToken": mfa_token,
            "profile": profile,
        }

    token, expires_at, session_id = create_access_token(
        {
            "username": user["username"],
            "role_name": profile["roleName"],
            "org_name": profile["orgName"],
            "tenant_id": tenant_id,
        }
    )
    await create_session(
        session_id=session_id,
        username=user["username"],
        token_expires_at=expires_at,
        user_agent=request.headers.get("user-agent"),
        ip=request.client.host if request.client else None,
        tenant_id=tenant_id,
    )
    response: dict[str, object] = {
        "token": token,
        "profile": profile,
    }
    # 022 T016：签发 refresh token，让 /refresh 轮换链路真正可达。
    refresh_pair = await _issue_refresh_token_pair(user["username"], tenant_id, session_id)
    if refresh_pair is not None:
        response["refreshToken"] = refresh_pair[0]
        response["refreshExpiresAt"] = refresh_pair[1]
    return response


def _password_matches(user: dict[str, Any], password: str) -> bool:
    password_hash = user.get("password_hash") or ""
    password_salt = user.get("password_salt") or ""
    return bool(password_hash and password_salt and verify_password(password, password_hash, password_salt))


async def _assert_tenant_login_allowed(tenant_id: str) -> None:
    """T040: archived (or otherwise non-active) tenants cannot log in (decision 13).

    The reserved platform identifier is never in the tenant registry and is
    handled by the platform bootstrap instead, so only non-reserved
    identifiers are checked.
    """
    if is_reserved_tenant_id(tenant_id) or tenant_id == PLATFORM_TENANT_ID:
        return
    db = get_db()
    tenant = await db["tenants"].find_one({"tenant_id": tenant_id}, {"status": 1})
    if tenant is None:
        # Unknown identifier: keep the legacy 401/403 semantics; a brand-new
        # tenant is always registered by provision_tenant before it is usable.
        return
    if str(tenant.get("status") or "") != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant is not active",
        )


class SSOExchangeRequest(BaseModel):
    """022 FR-14（T030）：SSO 令牌走 POST 换票，不出现在 URL 查询串。

    令牌作为请求体（``Content-Type: text/plain``）提交，等价于
    ``{"sso_token": "..."}``，从而避免令牌进入浏览器地址栏、访问日志、
    书签与分享链接。
    """

    sso_token: str = Field(..., min_length=16, max_length=4096, description="由 chat-api 签发的 SSO 票据")


def _verify_sso_token(sso_token: str) -> dict[str, Any]:
    """校验 chat-api 签发的 SSO 票据，返回其 subject。

    失败语义：**fail-closed** —— 签名不匹配、格式错误或已过期一律 401，
    不降级、不猜测。
    """
    parts = str(sso_token or "").split(".")
    if len(parts) != 2:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO 凭证格式不正确")
    encoded_payload, encoded_signature = parts

    import base64

    try:
        padded = encoded_payload + "=" * (-len(encoded_payload) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8"))
        sig_expected = base64.urlsafe_b64encode(
            hmac.new(
                settings.jwt_secret.encode("utf-8"),
                encoded_payload.encode("utf-8"),
                hashlib.sha256,
            ).digest()
        ).decode("utf-8").rstrip("=")
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO 凭证无效") from exc

    if not constant_time_equals(sig_expected, encoded_signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO 凭证签名无效")
    if payload.get("typ") != ADMIN_SSO_TICKET_TYPE:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO 凭证类型无效")
    if payload.get("iss") != ADMIN_SSO_TICKET_ISSUER:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO 凭证签发方无效")
    if payload.get("aud") != ADMIN_SSO_TICKET_AUDIENCE:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO 凭证受众无效")
    if payload.get("typ") in {ADMIN_ACCESS_TOKEN_TYPE, PORTAL_SSO_TICKET_TYPE}:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO 凭证类型无效")
    expires_at = int(payload.get("exp") or 0)
    if expires_at <= int(time.time()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO 凭证已过期，请重新进入")

    subject = payload.get("sub")
    if not isinstance(subject, dict) or not subject.get("username"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO 凭证无效")
    return dict(subject)


@router.post("/sso/exchange")
async def exchange_sso_token(
    payload: SSOExchangeRequest,
    request: Request,
    user_agent: str = Header(default="", alias="User-Agent"),
) -> dict[str, object]:
    """SSO 换票：用 chat-api 签发的一次性 SSO 票据换取管理端 access token。

    022 FR-14（T030 / QF-634）：令牌不再走 URL 查询串。
    1. **POST 请求体**承载令牌（不落地址栏 / 访问日志 / 书签 / 分享链接）；
    2. **一次性幂等**：票据内嵌的 ``session_id`` 在同一时刻只能换票一次，
       重放直接 401；
    3. **fail-closed**：签名、过期、格式任一不满足即拒绝。
    """
    subject = _verify_sso_token(payload.sso_token)

    session_id = str(subject.get("session_id") or "")
    if not session_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO 凭证无效")

    username = str(subject.get("username") or "")
    tenant_id = str(subject.get("tenant_id") or "default")
    db = get_db()

    account = await db["admin_accounts"].find_one({"username": username, "tenant_id": tenant_id})
    if not account or str(account.get("status") or "") != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="该账号不存在或已停用",
        )
    # A ticket may be exchanged after its tenant was archived or a forced
    # password reset was issued; enforce the same gates as password login.
    await _assert_tenant_login_allowed(tenant_id)
    await _assert_password_change_not_required(account)

    # 一次性幂等：先用 $setOnInsert 保证票据对应的 session 文档存在，再用
    # exchanged != True 条件原子领取，消除 check-then-act 并发重放窗口。
    sessions = db["admin_sessions"]
    await sessions.update_one(
        {"session_id": session_id},
        {
            "$setOnInsert": {
                "session_id": session_id,
                "username": username,
                "tenant_id": tenant_id,
                "status": "pending",
                "created_at": _now(),
                "exchanged": False,
            }
        },
        upsert=True,
    )
    claim = await sessions.update_one(
        {"session_id": session_id, "exchanged": {"$ne": True}},
        {"$set": {"exchanged": True, "exchanged_at": _now()}},
    )
    if not getattr(claim, "matched_count", 0):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="该 SSO 凭证已使用，请重新进入管理台",
        )

    access_token, expires_at, admin_session_id = create_access_token(
        {
            "username": username,
            "role_name": subject.get("role_name") or str(account.get("role_name") or ""),
            "org_name": subject.get("org_name") or str(account.get("org_name") or ""),
            "tenant_id": tenant_id,
        }
    )
    await create_session(
        admin_session_id,
        username,
        expires_at,
        user_agent=str(user_agent or "")[:256],
        ip=request.client.host if request.client else "",
        tenant_id=tenant_id,
    )
    return {
        "code": 0,
        "message": "单点登录换票成功",
        "data": {
            "accessToken": access_token,
            "expiresAt": expires_at,
            "sessionId": admin_session_id,
        },
    }


@router.post("/login")
async def login(payload: LoginRequest, request: Request) -> dict[str, object]:
    requested_tenant_id = payload.tenantId.strip()
    username = payload.username.strip()

    # QF-356: check rate limit before any database work.
    rate_limit_key = _login_rate_limit_key(request)
    _check_login_rate_limit(rate_limit_key)

    if requested_tenant_id:
        tenant_id = requested_tenant_id
        user = await find_account_by_username(username, tenant_id)
        if user is None:
            _record_login_failure(rate_limit_key)
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
        if user.get("status") != "active":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin user is disabled")
        await _assert_tenant_login_allowed(tenant_id)
        if not _password_matches(user, payload.password):
            _record_login_failure(rate_limit_key)
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
        # QF-358: clear rate limit on successful login.
        get_default_limiter().record_success(rate_limit_key)
        return await _issue_login_response(user, tenant_id, request)

    accounts = await list_accounts_by_username(username)
    matched_users = [
        account
        for account in accounts
        if account.get("status") == "active" and _password_matches(account, payload.password)
    ]

    if len(matched_users) > 1:
        candidates = [
            _candidate_from_user(user)
            for user in matched_users
            if not await _tenant_blocked_for_login(str(user.get("tenant_id") or ""))
        ]
        if not candidates:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant is not active")
        if len(candidates) > 1:
            return await _create_login_challenge(username, candidates)
        user = next(a for a in matched_users if str(a.get("tenant_id") or "") == str(candidates[0].get("tenantId")))
    else:
        user = matched_users[0] if matched_users else None

    if user is None:
        _record_login_failure(rate_limit_key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    if user.get("status") != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin user is disabled")
    tenant_id = str(user.get("tenant_id") or "").strip()
    if not tenant_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin user has no tenant")
    await _assert_tenant_login_allowed(tenant_id)
    # QF-358: clear rate limit on successful login.
    get_default_limiter().record_success(rate_limit_key)
    return await _issue_login_response(user, tenant_id, request)


async def _tenant_blocked_for_login(tenant_id: str) -> bool:
    """True when the tenant row exists and is not active (archived / purged)."""
    if is_reserved_tenant_id(tenant_id) or tenant_id == PLATFORM_TENANT_ID:
        return False
    db = get_db()
    tenant = await db["tenants"].find_one({"tenant_id": tenant_id}, {"status": 1})
    return tenant is not None and str(tenant.get("status") or "") != "active"


@router.post("/login/select-tenant")
async def select_tenant(payload: SelectTenantRequest, request: Request) -> dict[str, object]:
    db = get_db()
    now = _now()
    challenge = await db[LOGIN_CHALLENGE_COLLECTION].find_one(
        {"challenge_token": payload.challengeToken, "status": "active"}
    )
    if not challenge:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Login challenge not found")
    expires_at = _as_utc(challenge.get("expires_at"))
    if expires_at and expires_at < now:
        await db[LOGIN_CHALLENGE_COLLECTION].update_one(
            {"_id": challenge["_id"]},
            {"$set": {"status": "expired", "updated_at": now}},
        )
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Login challenge expired")

    candidates = list(challenge.get("candidates") or [])
    selected = next((item for item in candidates if str(item.get("tenantId") or "") == payload.tenantId), None)
    if not selected:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Selected organization is not available")

    user = await find_account_by_username(str(challenge.get("username") or ""), payload.tenantId)
    if user is None or user.get("status") != "active":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Admin user is unavailable")
    await _assert_tenant_login_allowed(str(payload.tenantId))

    claimed = await db[LOGIN_CHALLENGE_COLLECTION].update_one(
        {"_id": challenge["_id"], "status": "active"},
        {"$set": {"status": "used", "updated_at": now, "used_tenant_id": payload.tenantId}},
    )
    matched = getattr(claimed, "matched_count", None)
    if matched is None and isinstance(claimed, dict):
        matched = claimed.get("matched_count")
    if matched != 1:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Login challenge already used")
    return await _issue_login_response(user, payload.tenantId, request)


@router.get("/me")
async def me(current_user: dict = Depends(get_authenticated_admin)) -> dict[str, object]:
    return _profile_from_user(current_user, str(current_user["tenant_id"]))


@router.patch("/me")
async def update_me(
    payload: ProfileUpdateRequest,
    current_user: dict = Depends(get_authenticated_admin),
) -> dict[str, object]:
    tenant_id = str(current_user["tenant_id"])
    display_name = payload.name.strip()
    if not display_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="姓名不能为空")
    updated = await update_account_profile(
        str(current_user["username"]),
        tenant_id,
        {
            "display_name": display_name,
            "email": payload.email.strip(),
            "phone": payload.phone.strip(),
        },
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Admin user is unavailable")
    return _profile_from_user(updated, tenant_id)


@router.post("/me/password")
async def change_my_password(
    payload: PasswordChangeRequest,
    authorization: str | None = Header(default=None),
    current_user: dict = Depends(get_authenticated_admin),
) -> dict[str, bool]:
    if not _password_matches(current_user, payload.currentPassword):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="当前密码不正确")
    if payload.currentPassword == payload.newPassword:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="新密码不能与当前密码相同")

    # QF-338: enforce password strength policy server-side.
    strength_error = PasswordChangeRequest.validate_strength(payload.newPassword)
    if strength_error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=strength_error)

    tenant_id = str(current_user["tenant_id"])
    username = str(current_user["username"])
    # 022 T021：自助改密成功即视为已完成强制改密，清除标记。
    await set_account_password(
        username, payload.newPassword, tenant_id,
        must_change_password=False,
    )

    # 改密后撤销该账号的全部会话与刷新令牌，而非仅当前会话。
    db = get_db()
    await db["admin_sessions"].delete_many({"tenant_id": tenant_id, "username": username})
    await db[REFRESH_TOKEN_COLLECTION].delete_many({"tenant_id": tenant_id, "username": username})
    return {"success": True}


@router.post("/me/avatar")
async def upload_my_avatar(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_authenticated_admin),
) -> dict[str, object]:
    content_type = str(file.content_type or "").lower()
    ext = _avatar_extension(content_type, file.filename or "")
    max_bytes = int(settings.avatar_max_upload_mb or 2) * 1024 * 1024
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = await file.read(256 * 1024)
        if not chunk:
            break
        size += len(chunk)
        if size > max_bytes:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="头像文件不能超过 2MB")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="头像文件不能为空")
    _validate_avatar_signature(data, ext)

    tenant_id = str(current_user["tenant_id"])
    username = str(current_user["username"])
    relative_dir = f"admin-avatars/{_safe_path_part(tenant_id, 'default')}"
    filename = f"{_safe_path_part(username, 'user')}-{uuid.uuid4().hex}.{ext}"
    relative_path = f"{relative_dir}/{filename}"
    static_root = Path(settings.admin_static_dir).expanduser().resolve()
    target = (static_root / relative_path).resolve()
    if static_root not in target.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="头像路径无效")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)

    avatar_url = _avatar_public_url(relative_path)
    updated = await update_account_avatar(username, tenant_id, avatar_url)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Admin user is unavailable")
    return _profile_from_user(updated, tenant_id)


@router.post("/logout")
async def logout(
    authorization: str | None = Header(default=None),
    current_user: dict = Depends(get_authenticated_admin),
) -> dict[str, bool]:
    del current_user
    if authorization and authorization.startswith("Bearer "):
        token = authorization.replace("Bearer ", "", 1).strip()
        payload = decode_access_token(token)
        subject = payload.get("sub") or {}
        session_id = subject.get("session_id")
        if session_id:
            await revoke_session(str(session_id))
            await get_db()[REFRESH_TOKEN_COLLECTION].delete_many({"family_id": str(session_id)})
    return {"success": True}


# ── MFA / TOTP endpoints (QF-342~347) ──────────────────────────────────


class MfaEnableRequest(BaseModel):
    secret: str = Field(min_length=16, max_length=64)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class MfaDisableRequest(BaseModel):
    currentPassword: str = Field(min_length=1, max_length=128)


class MfaVerifyRequest(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


@router.post("/mfa/setup")
async def mfa_setup(current_user: dict = Depends(get_authenticated_admin)) -> dict[str, object]:
    """Generate a TOTP secret for MFA provisioning.

    Returns the base32 secret and an ``otpauth://`` URI that the frontend
    renders as a QR code.  The secret is NOT persisted until ``/mfa/enable``
    succeeds.
    """
    secret = generate_secret()
    uri = totp_uri(str(current_user.get("username") or ""), secret)
    return {"secret": secret, "otpauthUri": uri}


@router.post("/mfa/enable")
async def mfa_enable(
    payload: MfaEnableRequest,
    request: Request,
    authorization: str | None = Header(default=None),
    current_user: dict = Depends(get_authenticated_admin),
) -> dict[str, bool]:
    """Verify a TOTP code and persist the encrypted secret to enable MFA.

    Flow:
    1. Verify the TOTP code against the raw secret (from /mfa/setup).
    2. Encrypt the raw secret with AES-256-GCM using the JWT secret.
    3. Store ``mfa_secret_encrypted`` (for future verification) and
       ``mfa_secret_hash`` (for integrity check).
    4. Revoke the current session — user must re-login with MFA.

    022 Phase 1（T012）：绑定成功后发送变更通知（OQ-1：通道未接入时降级为
    审计事件）并落 FR-23 审计。
    """
    if not verify_totp(payload.secret, payload.code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="TOTP code is invalid")

    tenant_id = str(current_user["tenant_id"])
    username = str(current_user["username"])
    client_ip = mfa_gate.client_ip_from_request(request)
    master_key = str(settings.jwt_secret)
    secret_hash = hashlib.sha256(payload.secret.encode("utf-8")).hexdigest()
    secret_encrypted = encrypt_secret(payload.secret, master_key)
    await _store_mfa_secret(username, tenant_id, secret_hash, secret_encrypted)

    notification = await mfa_gate.notify_mfa_change(
        get_db(),
        tenant_id=tenant_id,
        username=username,
        event_type="mfa_enabled",
        detail={"role": str(current_user.get("role_name") or "")},
        client_ip=client_ip,
        audit_action=mfa_gate.AUDIT_MFA_ENABLE,
        decision=mfa_gate.DECISION_ALLOW,
    )

    # Revoke the current session — the user must re-login with MFA.
    if authorization and authorization.startswith("Bearer "):
        token = authorization.replace("Bearer ", "", 1).strip()
        decoded = decode_access_token(token)
        subject = decoded.get("sub") or {}
        session_id = subject.get("session_id")
        if session_id:
            await revoke_session(str(session_id))
    # 022 T012: 通知降级信息回显给调用方，便于前端提示「变更已记录」。
    return {"success": True, "notification": notification}


@router.post("/mfa/disable")
async def mfa_disable(
    payload: MfaDisableRequest,
    request: Request,
    authorization: str | None = Header(default=None),
    current_user: dict = Depends(get_authenticated_admin),
) -> dict[str, object]:
    """Disable MFA after verifying the current password.

    022 Phase 1（T012）：解绑需要校验当前口令（防止令牌被盗后静默降级），
    成功后发送变更通知并落 FR-23 审计；通知通道未接入时按 OQ-1 降级为
    审计事件，并在响应中回显 ``notification.degraded``。
    """
    if not _password_matches(current_user, payload.currentPassword):
        await mfa_gate.emit_mfa_audit(
            get_db(),
            tenant_id=str(current_user.get("tenant_id") or ""),
            actor_id=str(current_user.get("username") or ""),
            action=mfa_gate.AUDIT_MFA_DISABLE,
            decision=mfa_gate.DECISION_DENY,
            target_id=str(current_user.get("username") or ""),
            detail={"reason_code": "wrong_password"},
            client_ip=mfa_gate.client_ip_from_request(request),
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="当前密码不正确")

    tenant_id = str(current_user["tenant_id"])
    username = str(current_user["username"])
    was_high_privilege = mfa_gate.mp.is_high_privilege_role(current_user.get("role_name"))
    await _clear_mfa_secret(username, tenant_id)

    notification = await mfa_gate.notify_mfa_change(
        get_db(),
        tenant_id=tenant_id,
        username=username,
        event_type="mfa_disabled",
        detail={
            "role": str(current_user.get("role_name") or ""),
            "high_privilege_account": was_high_privilege,
        },
        client_ip=mfa_gate.client_ip_from_request(request),
        audit_action=mfa_gate.AUDIT_MFA_DISABLE,
        decision=mfa_gate.DECISION_ALLOW,
    )

    if authorization and authorization.startswith("Bearer "):
        token = authorization.replace("Bearer ", "", 1).strip()
        decoded = decode_access_token(token)
        subject = decoded.get("sub") or {}
        session_id = subject.get("session_id")
        if session_id:
            await revoke_session(str(session_id))
    return {
        "success": True,
        "notification": notification,
        # 高权限账号解绑 MFA 会在下次登录被闸门阻断（FR-2），提示前端。
        "highPrivilegeAccount": was_high_privilege,
    }


@router.post("/mfa/verify")
async def mfa_verify(payload: MfaVerifyRequest, request: Request) -> dict[str, object]:
    """Two-step login: verify TOTP code after password succeeds.

    The first step (``POST /login``) returns ``{"mfaRequired": true, "mfaToken": "..."}``.
    The client calls this endpoint with the mfaToken + TOTP code.  On success
    a real access token is issued.

    022 Phase 1（T011）：本端点接入 FR-3 限流与 FR-4 used_step 防重放 ——
    校验失败按 ``username + tenant_id + client_ip`` 维度计数，5 次/300s 后
    锁定；已通过校验的 TOTP step 在 90s 内不可重复使用。判定全程落 FR-23
    审计事件。
    """
    from app.core.db import get_db as _get_db

    try:
        decoded = decode_mfa_pending_token(payload.token)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="mfaToken expired or invalid")

    subject = decoded.get("sub") or {}
    username = str(subject.get("username") or "")
    tenant_id = str(subject.get("tenant_id") or "")
    session_id = str(subject.get("session_id") or "")
    if not username or not tenant_id or not session_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid mfaToken")

    db = _get_db()
    user_doc = await db["admin_accounts"].find_one({"username": username, "tenant_id": tenant_id})
    if not user_doc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    # Re-check account/tenant/password-change state at MFA completion time: the
    # mfaToken is valid for minutes and the account may have been disabled, the
    # tenant archived, or a forced password reset issued in between.
    if str(user_doc.get("status") or "") != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin user is disabled")
    await _assert_tenant_login_allowed(tenant_id)
    await _assert_password_change_not_required(user_doc)

    secret_hash = str(user_doc.get("mfa_secret_hash") or "")
    if not secret_hash:
        # MFA was disabled after the login started; fall through.
        token_out, expires_at, sid, refresh_pair = await _issue_mfa_login_response(
            db, user_doc, tenant_id, session_id
        )
        body: dict[str, object] = {
            "success": True,
            "accessToken": token_out,
            "expiresAt": expires_at,
            "sessionId": sid,
        }
        if refresh_pair is not None:
            body["refreshToken"] = refresh_pair[0]
            body["refreshExpiresAt"] = refresh_pair[1]
        return body

    # Decrypt the stored secret and verify the TOTP code.
    secret_encrypted = str(user_doc.get("mfa_secret_encrypted") or "")
    if not secret_encrypted:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="MFA secret not found")

    master_key = str(settings.jwt_secret)
    raw_secret = verify_and_decrypt(secret_encrypted, master_key)
    if not raw_secret:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="MFA secret integrity check failed")

    # Integrity check: verify the decrypted secret matches the stored hash.
    computed_hash = hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(computed_hash, secret_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="MFA secret integrity check failed")

    # 022 FR-3 + FR-4（T011）：限流 + used_step 防重放 + 审计
    client_ip = mfa_gate.client_ip_from_request(request)
    ok, verdict = await mfa_gate.check_and_consume_totp(
        db,
        username=username,
        tenant_id=tenant_id,
        code=payload.code,
        raw_secret=raw_secret,
        client_ip=client_ip,
        secret_hint=secret_hash[:16],
    )
    audit_action = (
        mfa_gate.AUDIT_MFA_VERIFY_OK
        if ok
        else (mfa_gate.AUDIT_MFA_REPLAY if verdict.reason_code == "replay_blocked" else mfa_gate.AUDIT_MFA_VERIFY_FAIL)
    )
    await mfa_gate.emit_mfa_audit(
        db,
        tenant_id=tenant_id,
        actor_id=username,
        action=audit_action,
        decision=mfa_gate.DECISION_ALLOW if ok else mfa_gate.DECISION_DENY,
        target_id=username,
        detail={
            "reason_code": verdict.reason_code,
            "attempts_remaining": verdict.attempts_remaining,
            "window_seconds": mfa_gate.mp.LOCKOUT_WINDOW_SECONDS,
        },
        client_ip=client_ip,
    )
    if not ok:
        if verdict.action == mfa_gate.mp.DECISION_LOCKED:
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail={
                    "message": verdict.message or "MFA 校验失败次数过多，账号已临时锁定",
                    "reason": verdict.reason_code,
                    "lockedUntil": (verdict.locked_until.isoformat() if verdict.locked_until else None),
                },
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": verdict.message or "TOTP code is invalid",
                "reason": verdict.reason_code,
                "attemptsRemaining": verdict.attempts_remaining,
            },
        )

    token_out, expires_at, sid, refresh_pair = await _issue_mfa_login_response(
        db, user_doc, tenant_id, session_id
    )
    body = {
        "success": True,
        "accessToken": token_out,
        "expiresAt": expires_at,
        "sessionId": sid,
    }
    if refresh_pair is not None:
        body["refreshToken"] = refresh_pair[0]
        body["refreshExpiresAt"] = refresh_pair[1]
    return body


async def _store_mfa_secret(username: str, tenant_id: str, secret_hash: str, secret_encrypted: str) -> None:
    """Persist the hashed and encrypted TOTP secret to the user's account document."""
    from app.core.db import get_db as _get_db

    db = _get_db()
    await db["admin_accounts"].update_one(
        {"username": username, "tenant_id": tenant_id},
        {
            "$set": {
                "mfa_enabled": True,
                "mfa_secret_hash": secret_hash,
                "mfa_secret_encrypted": secret_encrypted,
                "updated_at": _now(),
            }
        },
    )


async def _clear_mfa_secret(username: str, tenant_id: str) -> None:
    """Remove MFA secret from the user's account document."""
    from app.core.db import get_db as _get_db

    db = _get_db()
    await db["admin_accounts"].update_one(
        {"username": username, "tenant_id": tenant_id},
        {
            "$set": {"mfa_enabled": False, "updated_at": _now()},
            "$unset": {"mfa_secret_hash": "", "mfa_secret_encrypted": ""},
        },
    )


async def _issue_mfa_login_response(
    db, user_doc: dict, tenant_id: str, session_id: str
) -> tuple[str, int, str, tuple[str, int] | None]:
    """Issue a full access token after MFA verification succeeds.

    022 T016：同时签发 refresh token（family 复用原 session_id）。
    Returns ``(token, expires_at, session_id, refresh_pair | None)``。
    """
    username = str(user_doc.get("username") or "")
    display_name = str(user_doc.get("display_name") or username)
    token, expires_at, sid = create_access_token(
        {
            "username": username,
            "tenant_id": tenant_id,
            "display_name": display_name,
            "role_name": str(user_doc.get("role_name") or ""),
            "org_name": str(user_doc.get("org_name") or user_doc.get("group_code") or ""),
            "mfa_verified": True,
        },
        expires_in_seconds=3600,
    )
    # Reuse the original session_id if available, otherwise create a new one.
    await create_session(
        session_id=sid,
        username=username,
        token_expires_at=expires_at,
        tenant_id=tenant_id,
    )
    return token, expires_at, sid, await _issue_refresh_token_pair(username, tenant_id, sid)


# ── QF-350 / 022 FR-11 (T016): refresh token family ───────────────────────

REFRESH_TOKEN_COLLECTION = "admin_refresh_tokens"
RECOVERY_TOKEN_COLLECTION = "admin_recovery_tokens"


async def _issue_refresh_token_pair(
    username: str, tenant_id: str, session_id: str
) -> tuple[str, int] | None:
    """T016：为一次成功登录签发 refresh token，并登记 family 的首枚凭证。

    返回 ``(refresh_token, refresh_expires_at)``；存储失败时返回 ``None`` ——
    access token 不受影响，refresh 链路静默降级，避免因为 token 表故障把
    整条登录流程打断（fail-open，与 MFA 审计降级语义一致）。
    """
    db = get_db()
    try:
        refresh_token, expires_at, token_id, family_id = create_refresh_token(
            {"username": username, "tenant_id": tenant_id}, family_id=session_id
        )
        await db[REFRESH_TOKEN_COLLECTION].insert_one(
            {
                "token_id": token_id,
                "family_id": family_id,
                "username": username,
                "tenant_id": tenant_id,
                "created_at": int(time.time()),
                "is_current": True,
            }
        )
        return refresh_token, expires_at
    except Exception as exc:  # noqa: BLE001 - 存储故障降级，不阻断登录
        logger.warning(
            "refresh token issuance failed for %s/%s: %s", username, tenant_id, exc
        )
        return None


class RefreshTokenRequest(BaseModel):
    refreshToken: str = Field(min_length=50, max_length=500)


class SessionRevokeRequest(BaseModel):
    sessionId: str = Field(min_length=10, max_length=64)


class RecoveryRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    tenantId: str = Field(default="", max_length=64)


class RecoveryResetRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    newPassword: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)


def _epoch_seconds(value: Any) -> int:
    """把会话文档里混用的 datetime / epoch int / epoch float / ISO 字符串统一成 Unix 秒。

    `admin_sessions` 的历史写入既可能是 `datetime`（`create_session`）也可能是
    epoch int（refresh 轮换时写入），读路径列优先时还会拿到 TIMESTAMPTZ 列回写的
    ISO 字符串，读取侧必须全都吃。口径与 :func:`app.security.session_timeout.epoch_seconds`
    完全一致（naive 按 UTC 解释），避免两条会话链路对同一字段算出不同结果。
    """
    return epoch_seconds(value)


async def _revoke_refresh_family(
    db, family_id: str, tenant_id: str, username: str, *, reason: str
) -> None:
    """吊销整个 refresh family 并清理对应会话（QF-350 / 022 T016）。

    会话删除精确到 ``session_id == family_id``：``admin_sessions`` 历史文档
    不一定带 ``tenant_id``，用租户+用户名匹配会漏删或误删。
    """
    await db[REFRESH_TOKEN_COLLECTION].delete_many({"family_id": family_id})
    await db["admin_sessions"].delete_many(
        {"username": username, "session_id": family_id}
    )
    logger.warning(
        "refresh family revoked: reason=%s user=%s tenant=%s family=%s",
        reason, username, tenant_id, family_id[:8],
    )


@router.post("/refresh")
async def refresh_token(payload: RefreshTokenRequest) -> dict[str, object]:
    """QF-350: Rotate refresh token and detect replay.

    Flow:
    1. Decode the refresh token.
    2. 凭证不存在 → 吊销 family 并返回 401（未知 token 与重放同处置）。
    3. 凭证已被轮换消费（`is_current=False`）→ 重放攻击，吊销整个 family
       并清掉该用户在本租户下的所有会话，返回 401。
    4. 校验会话超时：绝对 24h（QF-352）/ 空闲 30min（022 T017）。
    5. 一次性轮换：旧凭证置为 `is_current=False`，签发新凭证与新 access token。
    """
    from app.repositories.admin_session_repository import create_session, revoke_session
    from app.repositories.org_user_repository import find_account_by_username

    try:
        decoded = decode_refresh_token(payload.refreshToken)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    subject = decoded.get("sub") or {}
    username = str(subject.get("username") or "")
    tenant_id = str(subject.get("tenant_id") or "")
    family_id = str(decoded.get("fid") or "")
    token_id = str(decoded.get("jti") or "")

    if not username or not tenant_id or not family_id or not token_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    db = get_db()
    now_ts = int(time.time())

    # ── QF-350 / 022 FR-11（T016）：一次性轮换 + 重放检测 ────────────────
    # `admin_refresh_tokens` 是"当前有效凭证登记表"：每个 token_id 恰好一条，
    # `is_current=True` 表示该凭证尚未被轮换消费过。
    credential = await db[REFRESH_TOKEN_COLLECTION].find_one({
        "token_id": token_id,
        "family_id": family_id,
        "username": username,
        "tenant_id": tenant_id,
    })
    if credential is None:
        # 从未签发、或整个 family 已被吊销 —— 与"重放"同样处置，统一清场。
        await _revoke_refresh_family(db, family_id, tenant_id, username, reason="unknown_token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        )
    if credential.get("is_current", True) is False:
        # 已被轮换消费的凭证再次出现 → 判定为重放，吊销整个 family 并踢掉会话。
        await _revoke_refresh_family(
            db, family_id, tenant_id, username, reason="replay_detected"
        )
        logger.warning(
            "refresh token replay detected: user=%s tenant=%s family=%s token=%s",
            username, tenant_id, family_id, token_id[:8],
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. All sessions revoked.",
        )

    # ── QF-352 / 022 FR-11（T017）：会话超时判定（绝对 24h / 空闲 30min）──
    session_doc = await db["admin_sessions"].find_one({
        "session_id": family_id,
        "tenant_id": tenant_id,
        "username": username,
    })
    if session_doc is None or session_doc.get("status") != "active":
        await _revoke_refresh_family(
            db, family_id, tenant_id, username, reason="session_not_active"
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is not active",
        )
    if session_doc:
        session_created = _epoch_seconds(session_doc.get("created_at"))
        last_activity = _epoch_seconds(session_doc.get("last_activity_at")) or session_created
        if session_created and (now_ts - session_created) > ABSOLUTE_TIMEOUT_SECONDS:
            await _revoke_refresh_family(
                db, family_id, tenant_id, username, reason="absolute_timeout"
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired. Please log in again.",
            )
        if last_activity and (now_ts - last_activity) > IDLE_TIMEOUT_SECONDS:
            await _revoke_refresh_family(
                db, family_id, tenant_id, username, reason="idle_timeout"
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired due to inactivity. Please log in again.",
            )
        # 刷新活动时间，作为下一次空闲判定的基准。
        await db["admin_sessions"].update_one(
            {"session_id": family_id},
            {"$set": {"last_activity_at": now_ts, "updated_at": now_ts}},
        )

    # ── 轮换：旧凭证置为非当前，新凭证登记为当前 ─────────────────────────
    user = await find_account_by_username(username, tenant_id)
    if user is None or user.get("status") != "active":
        await _revoke_refresh_family(
            db, family_id, tenant_id, username, reason="user_not_active"
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User is not available"
        )
    tenant_row = await db["tenants"].find_one({"tenant_id": tenant_id}, {"status": 1})
    if tenant_row is not None and str(tenant_row.get("status") or "") != "active":
        await _revoke_refresh_family(
            db, family_id, tenant_id, username, reason="tenant_not_active"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Tenant is not active"
        )

    # Atomically claim the current credential. Only one of N concurrent
    # refreshes can flip is_current from True to False; every loser is a replay
    # and revokes the whole family. This closes the read-then-write window
    # between the is_current check above and the write below.
    claimed = await db[REFRESH_TOKEN_COLLECTION].update_one(
        {
            "token_id": token_id,
            "family_id": family_id,
            "username": username,
            "tenant_id": tenant_id,
            "is_current": True,
        },
        {"$set": {"is_current": False, "rotated_at": now_ts}},
    )
    if getattr(claimed, "matched_count", 0) == 0:
        await _revoke_refresh_family(
            db, family_id, tenant_id, username, reason="replay_detected"
        )
        logger.warning(
            "refresh token replay detected (concurrent claim): user=%s tenant=%s family=%s token=%s",
            username, tenant_id, family_id, token_id[:8],
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. All sessions revoked.",
        )

    new_refresh, new_refresh_exp, new_token_id, new_family = create_refresh_token(
        {"username": username, "tenant_id": tenant_id},
        family_id=family_id,
    )
    await db[REFRESH_TOKEN_COLLECTION].insert_one({
        "token_id": new_token_id,
        "family_id": new_family,
        "username": username,
        "tenant_id": tenant_id,
        "created_at": now_ts,
        "is_current": True,
    })

    # Issue a new access token.
    token, expires_at, sid = create_access_token(
        {
            "username": username,
            "tenant_id": tenant_id,
            "display_name": str(user.get("display_name") or username),
            "role_name": str(user.get("role_name") or ""),
            "org_name": str(user.get("org_name") or user.get("group_code") or ""),
        },
        expires_in_seconds=3600,
        session_id=family_id,
    )
    await db["admin_sessions"].update_one(
        {"session_id": family_id, "tenant_id": tenant_id},
        {"$set": {"token_expires_at": expires_at, "updated_at": now_ts}},
    )

    return {
        "accessToken": token,
        "refreshToken": new_refresh,
        "expiresAt": expires_at,
        "refreshExpiresAt": new_refresh_exp,
        "sessionId": sid,
    }


# ── QF-354: Active session enumeration and remote revocation ──────────────


@router.get("/sessions")
async def list_sessions(
    authorization: str | None = Header(default=None),
    current_user: dict = Depends(get_authenticated_admin),
) -> dict[str, object]:
    """QF-354: List active sessions for the current user."""
    from app.repositories.admin_session_repository import list_sessions_for_user

    tenant_id = str(current_user["tenant_id"])
    username = str(current_user["username"])
    sessions = await list_sessions_for_user(username, tenant_id)

    current_session_id = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization.replace("Bearer ", "", 1).strip()
        try:
            decoded = decode_access_token(token)
            subject = decoded.get("sub") or {}
            current_session_id = subject.get("session_id")
        except ValueError:
            pass

    return {
        "sessions": [
            {
                "sessionId": s.get("session_id"),
                "createdAt": s.get("created_at"),
                "lastActivityAt": s.get("last_activity_at"),
                "expiresAt": s.get("token_expires_at"),
                "userAgent": s.get("user_agent"),
                "ip": s.get("ip"),
                "isCurrent": s.get("session_id") == current_session_id,
            }
            for s in sessions
        ],
    }


@router.post("/sessions/revoke")
async def revoke_session_endpoint(
    payload: SessionRevokeRequest,
    authorization: str | None = Header(default=None),
    current_user: dict = Depends(get_authenticated_admin),
) -> dict[str, bool]:
    """QF-354: Revoke a specific session."""
    from app.repositories.admin_session_repository import revoke_session

    tenant_id = str(current_user["tenant_id"])
    username = str(current_user["username"])

    # Verify the session belongs to the current user.
    db = get_db()
    session = await db["admin_sessions"].find_one(
        {"session_id": payload.sessionId, "tenant_id": tenant_id, "username": username}
    )
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    await revoke_session(payload.sessionId)
    # Also revoke all refresh tokens in this family.
    await db[REFRESH_TOKEN_COLLECTION].delete_many({"family_id": payload.sessionId, "tenant_id": tenant_id})
    return {"success": True}


# ── QF-357/363: Password recovery without leaking account existence ───────


@router.post("/recover/request")
async def request_recovery(payload: RecoveryRequest, request: Request) -> dict[str, object]:
    """QF-357/363: Request password recovery.

    Always returns the same response regardless of whether the account exists,
    to prevent account enumeration. The recovery token is sent via email/SMS
    (mocked here — in production, wire up an email service).
    """
    rate_limit_key = _recovery_rate_limit_key(request)
    _check_login_rate_limit(rate_limit_key)
    _record_login_failure(rate_limit_key)
    username = payload.username.strip()
    tenant_id = payload.tenantId.strip() or "default"

    # Always respond with the same message (QF-357: no account existence leak).
    response_message = "若该账号存在，恢复令牌已发送至您的注册邮箱"

    # Try to find the account. If found, generate a recovery token.
    from app.repositories.org_user_repository import find_account_by_username

    user = await find_account_by_username(username, tenant_id)
    if user and user.get("status") == "active":
        token, expires_at, token_hash = create_recovery_token(username, tenant_id, "password_reset")
        db = get_db()
        await db[RECOVERY_TOKEN_COLLECTION].insert_one({
            "token_hash": token_hash,
            "username": username,
            "tenant_id": tenant_id,
            "purpose": "password_reset",
            "expires_at": expires_at,
            "used": False,
            "created_at": int(time.time()),
        })
        # In production, send the token via email/SMS.
        # For now, return it for development/testing.
        import logging
        logger = logging.getLogger(__name__)
        logger.info("Recovery token generated for %s (dev mode: token returned in response)", mask_identifier(username))

    return {
        "success": True,
        "message": response_message,
    }


@router.post("/recover/reset")
async def reset_with_recovery(payload: RecoveryResetRequest, request: Request) -> dict[str, bool]:
    """QF-360/361: Reset password using a recovery token.

    - Token must be high-entropy, one-time, and short-lived.
    - After successful reset, the token is immediately invalidated.
    - All sessions for the account are revoked.
    """
    rate_limit_key = _recovery_rate_limit_key(request)
    _check_login_rate_limit(rate_limit_key)
    token = payload.token.strip()
    if not token or len(token) < 20:
        _record_login_failure(rate_limit_key)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token")

    token_hash = hash_recovery_token(token)
    db = get_db()

    # QF-361: validate expiry/purpose BEFORE consuming the token, so an
    # expired or wrong-purpose token is never burned on its first use. The
    # atomic consume below still guards concurrent redemption via used=False.
    doc = await db[RECOVERY_TOKEN_COLLECTION].find_one({"token_hash": token_hash})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="令牌已过期或已被使用")
    expires_at = int(doc.get("expires_at") or 0)
    if expires_at and int(time.time()) > expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="令牌已过期")
    purpose = str(doc.get("purpose") or "")
    username = str(doc.get("username") or "")
    if not username or purpose != "password_reset":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token")
    tenant_id = str(doc.get("tenant_id") or "")

    # Atomically consume the token (QF-360: bound to account and purpose).
    now_ts = int(time.time())
    claimed = await db[RECOVERY_TOKEN_COLLECTION].update_one(
        {"token_hash": token_hash, "used": False},
        {"$set": {"used": True, "used_at": now_ts}},
    )
    matched = getattr(claimed, "matched_count", None)
    if matched is None and isinstance(claimed, dict):
        matched = claimed.get("matched_count")
    if matched != 1:
        _record_login_failure(rate_limit_key)
        # QF-361: token expired or already used.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="令牌已过期或已被使用")

    # Validate new password strength.
    from app.api.routes.auth import PasswordChangeRequest
    strength_error = PasswordChangeRequest.validate_strength(payload.newPassword)
    if strength_error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=strength_error)

    # Update password.
    # 022 FR-13（T021）：一次性临时凭据是"逃生门" —— 用户亲手设置的新口令
    # 已确认为其本人意愿，因此清除强制改密标记。若此处也置 True 会形成死锁
    # （无法登录 → 无法改密 → 只能反复走重置流程）。
    from app.repositories.org_user_repository import set_account_password
    await set_account_password(
        username, payload.newPassword, tenant_id, must_change_password=False
    )

    # Revoke all sessions for this account.
    await db["admin_sessions"].delete_many({"tenant_id": tenant_id, "username": username})
    await db[REFRESH_TOKEN_COLLECTION].delete_many({"tenant_id": tenant_id, "username": username})
    get_default_limiter().record_success(rate_limit_key)

    return {"success": True}
