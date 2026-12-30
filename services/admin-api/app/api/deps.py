from __future__ import annotations

from app.product.authorization import authorize
from fastapi import Request, Header, HTTPException, status

from app.api.time_utils import parse_utc_datetime
from app.core.security import decode_access_token
from app.middleware import timeout as timeout_middleware
from app.core.tenant_identity import is_platform_tenant_id, is_reserved_tenant_id
from app.repositories.org_user_repository import find_account_by_username
from app.repositories.admin_session_repository import find_session
from app.core import db as core_db


async def _tenant_is_active(tenant_id: str) -> bool:
    db = core_db.get_db()
    row = await db["tenants"].find_one({"tenant_id": tenant_id}, {"status": 1})
    return row is None or str(row.get("status") or "") == "active"


async def _load_authenticated_account(authorization: str | None = None, request: Request | None = None) -> dict:
    """Decode the bearer token, verify the session and load the admin account.

    The tenant identifier comes **only** from the token subject — there is no
    ``bootstrap_tenant_id`` fallback any more (removing it is what closes the
    cross-tenant leak). An empty identifier is a hard 401.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")

    token = authorization.replace("Bearer ", "", 1).strip()
    try:
        payload = decode_access_token(token)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    subject = payload.get("sub") or {}
    username = subject.get("username")
    session_id = subject.get("session_id")
    tenant_id = str(subject.get("tenant_id") or "").strip()
    if not username or not session_id or not tenant_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")

    session = await find_session(str(session_id))
    if session is None or session.get("status") != "active":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session is not active")

    # 022 FR-11（T017）：空闲 30min / 绝对 24h 判定。这里是唯一加载会话的
    # 入口，因此判定覆盖全部需认证路由。
    verdict = await timeout_middleware.enforce_session_timeout(session)
    if not verdict.ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=timeout_middleware.rejection_detail(verdict),
        )
    await timeout_middleware.touch_session_activity(str(session_id))

    user = await find_account_by_username(str(username), tenant_id)
    if user is None or user.get("status") != "active":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin user is not available")
    if not await _tenant_is_active(tenant_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant is not active")

    # 会话身份绑定校验（上游新增）：mogo 用 tenant_id 取代 main_id，
    # 时间比较统一走 time_utils（PanWeiDB 读回时间列可能是字符串）。
    session_tenant_id = session.get("tenant_id")
    if session.get("username") != username or (
        session_tenant_id and str(session_tenant_id) != tenant_id
    ):
        raise HTTPException(status_code=401, detail="Session identity mismatch")
    session_created_at = parse_utc_datetime(session.get("created_at"))
    account_created_at = parse_utc_datetime(user.get("created_at"))
    if session_created_at and account_created_at and session_created_at < account_created_at:
        raise HTTPException(status_code=401, detail="Session predates account")
    # 上游新增：产品扩展的 admin_authorization 钩子。direct 调用（单测直接 await）
    # 没有 Request 上下文，跳过即可；生产路径一定带 Request。
    if request is not None:
        await authorize(request, user)

    role_name = user.get("role_name") or "组织管理员"
    org_name = user.get("org_name") or user.get("group_code") or "组织账户"
    return {
        **user,
        "tenant_id": tenant_id,
        "role_name": role_name,
        "org_name": org_name,
        "display_name": user.get("display_name") or user.get("username") or "",
    }


async def get_authenticated_admin(
    authorization: str | None = Header(default=None), request: Request = None,
) -> dict:
    """Any authenticated admin account, including the platform super-admin.

    Used by account-self endpoints (``/auth/me`` and friends) so the platform
    admin can manage its own profile.
    """
    return await _load_authenticated_account(authorization, request)


async def get_current_admin_user(
    authorization: str | None = Header(default=None), request: Request = None,
) -> dict:
    """Tenant-scoped admin dependency for business routes.

    Rejects missing / ``default`` / ``__platform__`` identifiers, so every
    business route is automatically guarded against the platform tenant
    (reverse guard, T022).
    """
    user = await _load_authenticated_account(authorization, request)
    if is_reserved_tenant_id(user["tenant_id"]):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant context is required")
    return user


async def get_current_platform_admin(
    authorization: str | None = Header(default=None), request: Request = None,
) -> dict:
    """Platform super-admin dependency: requires the reserved ``__platform__``."""
    user = await _load_authenticated_account(authorization, request)
    if not is_platform_tenant_id(user["tenant_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator privileges are required",
        )
    return user
