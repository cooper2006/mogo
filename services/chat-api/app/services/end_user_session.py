from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from pymongo.errors import PyMongoError

from app.core.ids import is_valid_backend_id, to_backend_id
from fastapi import HTTPException

from app.core.config import get_settings
from app.core.db import get_db
from app.core.end_user_auth import parse_and_verify_session_token
from app.core.tenant import add_tenant_scope, resolve_tenant_id
from app.services.end_user_tenant_access import is_tenant_selectable
from app.security.session_timeout import (
    ABSOLUTE_TIMEOUT_SECONDS,
    IDLE_TIMEOUT_SECONDS,
    REASON_ABSOLUTE,
    REASON_IDLE,
    enforce_session_timeout,
    rejection_detail,
)


USER_COLLECTION = "end_users"
USER_SESSION_COLLECTION = "end_user_sessions"

logger = logging.getLogger(__name__)

ACTIVITY_INTERVAL = timedelta(minutes=1)  # 心跳写入最小间隔，避免每个请求都写库
RENEWAL_MIN_GAIN = timedelta(minutes=1)  # 续期余量不足时跳过写库

# 022 FR-11（T018）：会话超时窗口与 admin-api 保持一致。
SESSION_IDLE_TIMEOUT_SECONDS = IDLE_TIMEOUT_SECONDS
SESSION_ABSOLUTE_TIMEOUT_SECONDS = ABSOLUTE_TIMEOUT_SECONDS
#: chat-api 会话文档使用的时间字段（datetime，非 epoch）。
LAST_SEEN_FIELD = "last_seen_at"


def extract_bearer_token(authorization: str | None) -> str:
    raw = str(authorization or "").strip()
    if not raw.lower().startswith("bearer "):
        return ""
    return raw[7:].strip()


def _activity_due(session_doc: dict[str, Any], now: datetime) -> bool:
    """Whether the heartbeat (last_seen_at) needs to be written for this request."""
    last_seen = session_doc.get(LAST_SEEN_FIELD)
    if isinstance(last_seen, str):
        try:
            last_seen = datetime.fromisoformat(last_seen)
        except ValueError:  # fail-open-exempt: 时间戳解析失败视为心跳到期，仅触发刷新 last_seen_at，不参与权限放行
            return True
    if not isinstance(last_seen, datetime):
        return True
    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)
    else:
        last_seen = last_seen.astimezone(timezone.utc)
    return now - last_seen >= ACTIVITY_INTERVAL


async def resolve_session_user(authorization: str | None) -> dict:
    settings = get_settings()
    token_id = parse_and_verify_session_token(
        settings.END_USER_AUTH_SECRET,
        extract_bearer_token(authorization),
    )
    if not token_id:
        raise HTTPException(status_code=401, detail="invalid_token")

    db = get_db()
    session_doc = await db[USER_SESSION_COLLECTION].find_one(
        {"token_id": token_id, "status": "active"}
    )
    if not session_doc:
        raise HTTPException(status_code=401, detail="session_not_found")

    now = datetime.now(tz=timezone.utc)
    # MongoDB is read without tz_aware, so datetimes come back naive (UTC).
    # Normalise to aware UTC before comparing, matching quota_policy.py.
    expires_at = session_doc.get("expires_at")
    if expires_at is not None:
        if isinstance(expires_at, str):
            expires_at = datetime.fromisoformat(expires_at)
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < now:
            await db[USER_SESSION_COLLECTION].update_one(
                {"_id": session_doc["_id"]},
                {"$set": {"status": "expired", "updated_at": now}},
            )
            raise HTTPException(status_code=401, detail="session_expired")

    # 022 FR-11（T018）：空闲 30min / 绝对 24h 判定。
    verdict = await enforce_session_timeout(
        session_doc,
        last_activity_field=LAST_SEEN_FIELD,
        idle_limit_seconds=SESSION_IDLE_TIMEOUT_SECONDS,
        absolute_limit_seconds=SESSION_ABSOLUTE_TIMEOUT_SECONDS,
    )
    if not verdict.ok:
        await db[USER_SESSION_COLLECTION].update_one(
            {"_id": session_doc["_id"]},
            {"$set": {"status": "expired", "updated_at": now}},
        )
        detail = rejection_detail(verdict)
        detail["reason"] = (
            REASON_IDLE if verdict.reason == REASON_IDLE else REASON_ABSOLUTE
        )
        raise HTTPException(status_code=401, detail=detail)

    user_id = str(session_doc.get("user_id") or "")
    if not is_valid_backend_id(user_id):
        raise HTTPException(status_code=401, detail="invalid_session_user")

    tenant_id = resolve_tenant_id(session_doc.get("tenant_id"))
    if not await is_tenant_selectable(db, tenant_id):
        raise HTTPException(status_code=403, detail="tenant_not_active")
    user_doc = await db[USER_COLLECTION].find_one(
        add_tenant_scope({"_id": to_backend_id(user_id), "status": "active"}, tenant_id)
    )
    if not user_doc:
        raise HTTPException(status_code=401, detail="user_not_found")

    # R-04: resolve the caller's primary organization so org-scoped memories
    # can be bounded by organization rather than tenant. The field is set by
    # _assign_user_primary_department (auth.py:800) and is empty for users
    # who have never been assigned to a department.
    org_id = str(user_doc.get("primary_org_id") or "")

    # 022 FR-11：滑动续期。``expires_at`` 原本只在登录时写一次（TTL 默认 1h），
    # 持续活跃的用户到点也会被强制重登 —— 与「空闲 30min / 绝对 24h」的口径不符。
    # 这里在每个通过校验的请求上把有效期往后推，但封顶在登录时刻起的绝对上限，
    # 避免续期把 24h 绝对窗口无限延长。token 本身只承载 ``token_id``，续期无需换发。
    renewed_expires_at: datetime | None = None
    if expires_at is not None:
        ttl_seconds = max(300, int(get_settings().END_USER_AUTH_TOKEN_TTL_SECONDS))
        renewed_expires_at = now + timedelta(seconds=ttl_seconds)
        created_at = session_doc.get("created_at")
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at)
        if isinstance(created_at, datetime):
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            absolute_deadline = created_at + timedelta(seconds=SESSION_ABSOLUTE_TIMEOUT_SECONDS)
            if renewed_expires_at > absolute_deadline:
                renewed_expires_at = absolute_deadline
        # 已过期（含被判过期但未写回）时不续期，交给上面的 401 分支处理；
        # 剩余有效期已经接近满 TTL 时也没有可续空间，避免每个请求都写库。
        if renewed_expires_at <= expires_at + RENEWAL_MIN_GAIN:
            renewed_expires_at = None

    update_fields: dict[str, Any] = {}
    if renewed_expires_at is not None:
        update_fields["expires_at"] = renewed_expires_at
        session_doc["expires_at"] = renewed_expires_at
    if _activity_due(session_doc, now):
        update_fields[LAST_SEEN_FIELD] = now
    if update_fields:
        update_fields["updated_at"] = now
        try:
            await db[USER_SESSION_COLLECTION].update_one(
                {"_id": session_doc["_id"]},
                {"$set": update_fields},
            )
        except PyMongoError:
            # 会话活动/续期属于可选的写侧遥测：数据库写失败不得让已通过的认证失败。
            logger.warning(
                "Session activity update deferred after a database failure",
                extra={"event": "auth.session_activity_deferred"},
                exc_info=True,
            )
    return {"session": session_doc, "user": user_doc, "tenant_id": tenant_id, "org_id": org_id}
