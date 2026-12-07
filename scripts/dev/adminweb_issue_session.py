"""在 admin-api 容器内签发一个管理员会话令牌（仅用于本地视觉验证）。

复用后端自身的 create_access_token + create_session 写入逻辑，
不修改任何业务数据，只新增一条 admin_sessions 会话记录。

注意：容器内 admin-api 进程的 JWT secret 必须与签发时一致，否则 token 会被判
「Invalid token signature」。本地栈把 secret 持久化在 /run/askai-secrets/runtime.env
（ASKAI_ADMIN_JWT_SECRET），故签发前须 source 该文件。

用法：
    docker exec -i mogo-admin-api-1 sh -c \
        '. /run/askai-secrets/runtime.env; export ASKAI_ADMIN_JWT_SECRET; python -' \
        < scripts/dev/adminweb_issue_session.py <username>
"""

import asyncio
import json
import sys

from app.core.db import get_db, init_backend
from app.core.security import create_access_token
from app.repositories.admin_session_repository import create_session


async def main() -> None:
    username = sys.argv[1] if len(sys.argv) > 1 else "admin"
    await init_backend()
    db = get_db()

    user = await db["admin_accounts"].find_one({"username": username})
    if not user:
        raise SystemExit(f"admin account not found: {username}")

    tenant_id = str(user.get("tenant_id") or "")
    profile = {
        "name": user.get("display_name") or user.get("username") or "",
        "roleName": user.get("role_name") or "组织管理员",
        "orgName": user.get("org_name") or user.get("group_code") or "组织账户",
        "username": user.get("username") or "",
        "email": user.get("email") or "",
        "phone": user.get("phone") or "",
        "avatarUrl": user.get("avatar_url") or "",
        "avatarUpdatedAt": "",
        "lastLoginAt": "",
        "tenantId": tenant_id,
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
        user_agent="local-visual-probe",
        ip="127.0.0.1",
        tenant_id=tenant_id,
    )

    print(
        json.dumps(
            {"token": token, "profile": profile, "tenantId": tenant_id},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
