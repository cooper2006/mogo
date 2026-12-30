from __future__ import annotations

from app.core.config import settings
from app.core.db import get_db
from app.repositories.org_user_repository import (
    ACCOUNT_COLLECTION,
    ensure_indexes as ensure_org_user_indexes,
    ensure_bootstrap_account,
    ensure_group_exists,
)
from app.repositories.admin_session_repository import ensure_indexes as ensure_session_indexes
from app.repositories.setup_repository import get_setup_state


async def bootstrap_admin_user() -> None:
    await ensure_session_indexes()
    await ensure_org_user_indexes()
    setup_state = await get_setup_state()
    # 上游新增：一次性向导建出的平台超管补齐 is_system_operator 标记。
    # mogo 的 setup_state 记录的是 platform_admin_username + __platform__ 租户。
    if (
        setup_state
        and setup_state.get("completed")
        and setup_state.get("tenant_id")
        and setup_state.get("platform_admin_username")
    ):
        await get_db()[ACCOUNT_COLLECTION].update_one(
            {
                "tenant_id": setup_state["tenant_id"],
                "username": setup_state["platform_admin_username"],
                "is_protected": True,
                "is_system_operator": {"$exists": False},
            },
            {"$set": {"is_system_operator": True}},
        )

    if settings.tenant_bootstrap_admin_enabled:
        tenant_id = str((setup_state or {}).get("tenant_id") or "").strip() or settings.bootstrap_tenant_id
        org_name = str((setup_state or {}).get("org_name") or "").strip() or settings.tenant_bootstrap_admin_org_name

        await ensure_group_exists(
            name="系统管理员",
            code="system_admin",
            tenant_id=tenant_id,
            description="系统内置账号组",
        )
        await ensure_bootstrap_account(
            tenant_id=tenant_id,
            username=settings.tenant_bootstrap_admin_username,
            password=settings.tenant_bootstrap_admin_password,
            display_name=settings.tenant_bootstrap_admin_display_name,
            role_name=settings.tenant_bootstrap_admin_role_name,
            org_name=org_name,
            group_code="system_admin",
        )
