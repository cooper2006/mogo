"""Restrict host-wide package and image transfer to system operators."""

from __future__ import annotations

from fastapi import Depends, HTTPException

from app.api.deps import get_current_admin_user


async def get_system_operator(admin: dict = Depends(get_current_admin_user)) -> dict:
    # mogo 契约（Round46）：租户 ``system_admin`` 账号组允许访问系统运维接口，
    # 不得收紧成只允许 platform_admin。受保护 + system_operator 标记同样放行。
    if (admin.get("is_protected") and admin.get("is_system_operator")) or str(
        admin.get("group_code") or ""
    ) == "system_admin":
        return admin
    raise HTTPException(status_code=403, detail="system_operator_required")
