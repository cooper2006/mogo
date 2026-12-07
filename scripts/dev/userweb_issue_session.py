"""在 chat-api 容器内签发一个终端用户会话令牌（仅用于本地视觉验证）。

复用后端自身的 build_session_token + end_user_sessions 表写入逻辑，
不修改任何业务数据，只新增一条会话记录（session TTL 与真实登录一致）。

用法：
    docker exec -i mogo-chat-api-1 python - < login_name
"""

import asyncio
import json
import secrets
import sys
from datetime import datetime, timedelta, timezone

from app.core.config import get_settings
from app.core.db import get_db, init_backend
from app.core.end_user_auth import build_session_token
from app.core.tenant import resolve_tenant_id


async def main() -> None:
    login_name = sys.argv[1] if len(sys.argv) > 1 else "huanglei"
    await init_backend()
    db = get_db()
    settings = get_settings()

    cursor = db["end_users"].find({"login_name": login_name, "deleted_at": None})
    docs = await cursor.to_list(length=5)
    if not docs:
        raise SystemExit(f"user not found: {login_name}")
    user = docs[0]

    token_id = secrets.token_urlsafe(24)
    token = build_session_token(settings.END_USER_AUTH_SECRET, token_id)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=max(300, int(settings.END_USER_AUTH_TOKEN_TTL_SECONDS)))

    await db["end_user_sessions"].insert_one(
        {
            "token_id": token_id,
            "user_id": str(user["_id"]),
            "username": str(user.get("login_name") or ""),
            "tenant_id": resolve_tenant_id(user.get("tenant_id")),
            "available_tenants": [],
            "status": "active",
            "created_at": now,
            "updated_at": now,
            "last_seen_at": now,
            "expires_at": expires_at,
        }
    )

    print(json.dumps({
        "token": token,
        "username": str(user.get("login_name") or ""),
        "displayName": str(user.get("display_name") or ""),
        "userId": str(user["_id"]),
        "tenantId": resolve_tenant_id(user.get("tenant_id")),
        "profile": {
            "username": str(user.get("login_name") or ""),
            "displayName": str(user.get("display_name") or ""),
            "email": str(user.get("email") or ""),
            "tenantId": resolve_tenant_id(user.get("tenant_id")),
            "roles": [],
        },
    }, ensure_ascii=False))


asyncio.run(main())
