"""Restrict host-wide package and image transfer to system operators."""

from __future__ import annotations

from fastapi import Depends, HTTPException

from app.api.deps import get_current_platform_admin
from app.core.tenant_identity import is_platform_tenant_id
from app.services.platform_bootstrap import PLATFORM_ADMIN_GROUP_CODE


async def get_system_operator(admin: dict = Depends(get_current_platform_admin)) -> dict:
    if (
        admin.get("group_code") != PLATFORM_ADMIN_GROUP_CODE
        or not is_platform_tenant_id(admin.get("tenant_id"))
    ):
        raise HTTPException(status_code=403, detail="system_operator_required")
    return admin
