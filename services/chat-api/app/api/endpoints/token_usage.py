from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel

from app.api.endpoints.auth import _resolve_session_user
from app.api.principal import _identity_tenant
from app.core.tenant import resolve_tenant_id
from app.services.token_usage_service import token_usage_service

router = APIRouter()
# 分页深度上限：避免无界 offset 触发整表聚合后再切片。
MAX_TOKEN_USAGE_OFFSET = 10000


class ApiResponse(BaseModel):
    code: int = 0
    message: Optional[str] = None
    data: object | None = None


@router.get("/token-usage", response_model=ApiResponse)
async def list_token_usage(
    user_id: str = Query("", alias="userId"),
    tenant_id: Optional[str] = Query(None, alias="tenantId"),
    offset: int = Query(0, ge=0, le=MAX_TOKEN_USAGE_OFFSET),
    limit: int = Query(20, ge=1, le=100),
    q: str = Query(""),
    stage: str = Query(""),
    status: str = Query(""),
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    resolved = await _resolve_session_user(authorization)
    current_user_id = str(resolved["user"].get("_id") or "")
    if not current_user_id:
        raise HTTPException(status_code=401, detail="Authenticated user identity is missing")
    scoped_tenant_id = _identity_tenant(resolved)
    data = await token_usage_service.list_logs(
        user_id=current_user_id,
        tenant_id=scoped_tenant_id,
        offset=offset,
        limit=limit,
        query=q,
        stage=stage,
        status=status,
    )
    return ApiResponse(code=0, message="success", data=data)
