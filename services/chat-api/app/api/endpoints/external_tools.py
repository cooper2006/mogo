from __future__ import annotations
from app.core.tenant import DEFAULT_TENANT_ID

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.services.external_tools import external_tool_registry, external_tool_service
from app.governance.position_policy import MongoEmployeePolicyResolver
from app.api.principal import ApiPrincipal, require_api_principal
from app.product.resource_access import filter_allowed_resource_ids, resource_is_allowed

router = APIRouter(dependencies=[Depends(require_api_principal)])


class ApiResponse(BaseModel):
    code: int = 0
    message: Optional[str] = None
    data: Optional[object] = None


class ToolTestPayload(BaseModel):
    input: dict[str, Any] = Field(default_factory=dict)


class ToolDraftTestPayload(BaseModel):
    tool: dict[str, Any] = Field(default_factory=dict)
    input: dict[str, Any] = Field(default_factory=dict)


class ToolDescriptionGeneratePayload(BaseModel):
    # T041：原 default="" 与 min_length=1 冲突，OpenAPI 生成 default '' 违反 minLength=1
    # （openapi-spec-validator 报 INVALID）。消费方（user-web `generateToolDescription`）
    # 类型里 name 本就是必填，改为 required 与消费方一致（FR-18）。
    name: str = Field(min_length=1, max_length=120)
    type: str = Field(default="http")
    existingDescription: str = Field(default="")


class ToolPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    type: str = Field(default="http")
    description: str = ""
    usageHint: str = ""
    tags: list[str] = Field(default_factory=list)
    status: str = "disabled"
    config: dict[str, Any] = Field(default_factory=dict)


def _require_user_id(user_id: str) -> str:
    uid = str(user_id or "").strip()
    if not uid:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="missing userId")
    return uid


async def _require_tool_access(tenant_id: str, user_id: str, tool_id: str | None = None):
    policy = await MongoEmployeePolicyResolver().resolve(tenant_id, user_id)
    if tool_id is not None and not policy.allows_external_tool(tool_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="当前岗位未开通该工具")
    return policy


@router.get("/external-tools/my", response_model=ApiResponse)
async def list_user_external_tools(
    user_id: str = Query("", alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
) -> ApiResponse:
    uid = _require_user_id(user_id)
    data = await external_tool_service.list(tenant_id, scope="user", owner_user_id=uid)
    policy = await _require_tool_access(tenant_id, uid)
    data = [row for row in data if policy.allows_external_tool(str(row.get("id") or row.get("_id") or ""))]
    return ApiResponse(data=data)


@router.post("/external-tools/my", response_model=ApiResponse)
async def create_user_external_tool(
    payload: ToolPayload,
    user_id: str = Query("", alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
) -> ApiResponse:
    uid = _require_user_id(user_id)
    policy = await _require_tool_access(tenant_id, uid)
    if policy.tool_access_mode != "all":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="当前岗位不能创建新的工具连接")
    try:
        data = await external_tool_service.create(payload.model_dump(), tenant_id, scope="user", owner_user_id=uid)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ApiResponse(data=data)


@router.get("/external-tools/my/{tool_id}", response_model=ApiResponse)
async def get_user_external_tool(
    tool_id: str,
    user_id: str = Query("", alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
) -> ApiResponse:
    uid = _require_user_id(user_id)
    await _require_tool_access(tenant_id, uid, tool_id)
    data = await external_tool_service.get(tool_id, tenant_id, scope="user", owner_user_id=uid)
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="工具连接不存在")
    return ApiResponse(data=data)


@router.put("/external-tools/my/{tool_id}", response_model=ApiResponse)
async def update_user_external_tool(
    tool_id: str,
    payload: ToolPayload,
    user_id: str = Query("", alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
) -> ApiResponse:
    uid = _require_user_id(user_id)
    await _require_tool_access(tenant_id, uid, tool_id)
    try:
        data = await external_tool_service.update(tool_id, payload.model_dump(), tenant_id, scope="user", owner_user_id=uid)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="工具连接不存在")
    return ApiResponse(data=data)


@router.patch("/external-tools/my/{tool_id}", response_model=ApiResponse)
async def patch_user_external_tool(
    tool_id: str,
    payload: dict[str, Any],
    user_id: str = Query("", alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
) -> ApiResponse:
    uid = _require_user_id(user_id)
    await _require_tool_access(tenant_id, uid, tool_id)
    try:
        data = await external_tool_service.update(tool_id, payload, tenant_id, scope="user", owner_user_id=uid)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="工具连接不存在")
    return ApiResponse(data=data)


@router.delete("/external-tools/my/{tool_id}", response_model=ApiResponse)
async def delete_user_external_tool(
    tool_id: str,
    user_id: str = Query("", alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
) -> ApiResponse:
    uid = _require_user_id(user_id)
    await _require_tool_access(tenant_id, uid, tool_id)
    ok = await external_tool_service.delete(tool_id, tenant_id, scope="user", owner_user_id=uid)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="工具连接不存在")
    return ApiResponse(data={"id": tool_id})


@router.get("/external-tools/registry", response_model=ApiResponse)
async def list_external_tool_registry(
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
    principal: ApiPrincipal = Depends(require_api_principal),
) -> ApiResponse:
    data = await external_tool_registry.list_enabled_descriptors(tenant_id)
    # 组织级工具授权：终端用户只能看到发行版策略允许的工具（9b65e501 引入，
    # 7140ef24 合并时被丢弃，导致越权可见）。
    if principal.kind == "end_user":
        allowed = await filter_allowed_resource_ids(
            "tool",
            main_id=principal.tenant_id,
            user_id=principal.user_id,
            resource_ids=(str(item.get("id") or item.get("_id") or "") for item in data),
        )
        data = [item for item in data if str(item.get("id") or item.get("_id") or "") in allowed]
    return ApiResponse(data=data)


@router.post("/external-tools/{tool_id}/test", response_model=ApiResponse)
async def test_external_tool(
    tool_id: str,
    payload: ToolTestPayload,
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
    principal: ApiPrincipal = Depends(require_api_principal),
) -> ApiResponse:
    if principal.kind == "end_user" and not await resource_is_allowed(
        "tool",
        main_id=principal.tenant_id,
        user_id=principal.user_id,
        resource_id=tool_id,
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="当前用户无权使用该工具")
    try:
        data = await external_tool_service.test(tool_id, payload.input, tenant_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ApiResponse(data=data)


@router.post("/external-tools/my/{tool_id}/test", response_model=ApiResponse)
async def test_user_external_tool(
    tool_id: str,
    payload: ToolTestPayload,
    user_id: str = Query("", alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
) -> ApiResponse:
    uid = _require_user_id(user_id)
    await _require_tool_access(tenant_id, uid, tool_id)
    data = await external_tool_service.test(tool_id, payload.input, tenant_id, scope="user", owner_user_id=uid)
    return ApiResponse(data=data)


@router.post("/external-tools/test-draft", response_model=ApiResponse)
async def test_draft_external_tool(payload: ToolDraftTestPayload, tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId")) -> ApiResponse:
    data = await external_tool_service.test_draft(payload.tool, payload.input, tenant_id)
    return ApiResponse(data=data)


@router.post("/external-tools/{tool_id}/discover", response_model=ApiResponse)
async def discover_mcp_tools(
    tool_id: str,
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
    principal: ApiPrincipal = Depends(require_api_principal),
) -> ApiResponse:
    if principal.kind == "end_user" and not await resource_is_allowed(
        "tool",
        main_id=principal.tenant_id,
        user_id=principal.user_id,
        resource_id=tool_id,
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="当前用户无权使用该 MCP 服务")
    try:
        data = await external_tool_service.discover_mcp_tools(tool_id, tenant_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ApiResponse(data=data)


@router.post("/external-tools/my/{tool_id}/discover", response_model=ApiResponse)
async def discover_user_mcp_tools(
    tool_id: str,
    user_id: str = Query("", alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
) -> ApiResponse:
    uid = _require_user_id(user_id)
    await _require_tool_access(tenant_id, uid, tool_id)
    try:
        data = await external_tool_service.discover_mcp_tools(tool_id, tenant_id, scope="user", owner_user_id=uid)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ApiResponse(data=data)


@router.post("/external-tools/generate-description", response_model=ApiResponse)
async def generate_external_tool_description(
    payload: ToolDescriptionGeneratePayload,
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
) -> ApiResponse:
    try:
        data = await external_tool_service.generate_description(
            name=payload.name,
            tool_type=payload.type,
            existing_description=payload.existingDescription,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ApiResponse(data=data)
