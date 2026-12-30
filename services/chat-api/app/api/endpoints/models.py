from __future__ import annotations
from app.infrastructure.observability.config import log_print

import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.tenant import DEFAULT_TENANT_ID, resolve_tenant_id
from app.llm.configured_image_models import list_image_model_options
from app.llm.configured_models import (
    ModelConfigError,
    get_llm_client_by_model_id,
    list_model_options,
    list_chat_model_options,
    update_model_health,
)
from app.services.image_generation import generate_image_asset
from app.services.model_vision_probe import probe_model_vision
from app.llm.types import Message, Role
from app.api.principal import ApiPrincipal, require_api_principal
from .reasoning_preferences import router as preferences_router

router = APIRouter(dependencies=[Depends(require_api_principal)])
router.include_router(preferences_router)


def _scoped_tenant(requested: str, principal: ApiPrincipal) -> str:
    """end_user 只能访问自身租户；admin_service 可用请求指定的租户。"""
    if principal.kind == "end_user":
        return resolve_tenant_id(principal.tenant_id)
    return resolve_tenant_id(requested)


class ModelTestPayload(BaseModel):
    preview: dict | None = None
    prompt: str = Field(default="请用一句话回复当前模型连接测试。", max_length=500)
    tenant_id: str = Field(default=DEFAULT_TENANT_ID)


class ImageModelTestPayload(BaseModel):
    prompt: str = Field(default="生成一张简洁的科技感封面背景，不要文字。", max_length=2000)
    tenant_id: str = Field(default=DEFAULT_TENANT_ID)
    size: str | None = Field(default=None, max_length=40)


@router.get("/models/available")
async def available_models(
    tenant_id: str = Query(default=DEFAULT_TENANT_ID),
    capability: str = Query(default="chat"),
    principal: ApiPrincipal = Depends(require_api_principal),
) -> dict[str, Any]:
    resolved_tenant_id = _scoped_tenant(tenant_id, principal)
    token = str(capability or "chat").strip() or "chat"
    if token == "chat":
        options = await list_chat_model_options(resolved_tenant_id)
    else:
        options = await list_model_options(resolved_tenant_id, capability=token)
    return {"code": 0, "data": options}


@router.get("/models/images/available")
async def available_image_models(
    tenant_id: str = Query(default=DEFAULT_TENANT_ID),
    principal: ApiPrincipal = Depends(require_api_principal),
) -> dict[str, Any]:
    options = await list_image_model_options(_scoped_tenant(tenant_id, principal))
    return {"code": 0, "data": options}


@router.post("/models/{model_id}/test/stream")
async def stream_model_test(
    model_id: str,
    payload: Optional[ModelTestPayload] = None,
    principal: ApiPrincipal = Depends(require_api_principal),
) -> StreamingResponse:
    preview = payload.preview if payload else None
    if preview is not None and (not isinstance(principal, ApiPrincipal) or principal.kind != "admin_service"):
        raise HTTPException(403, "admin_required")
    tenant_id = _scoped_tenant(payload.tenant_id if payload else "", principal)
    prompt = (payload.prompt if payload else "") or "请用一句话回复当前模型连接测试。"

    async def event_stream():
        final_text = ""
        try:
            if preview is None:
                await update_model_health(model_id, tenant_id, "unknown", "")
            yield _sse({"type": "start", "message": "正在连接模型..."})
            client = await get_llm_client_by_model_id(
                model_id,
                tenant_id=tenant_id,
                streaming=True,
                **({"reasoning_preview": preview} if preview is not None else {}),
                intent="chat",
                stage="model_connectivity_test",
                output_spec={"tenant_id": tenant_id, "model_id": model_id},
            )
            messages = [
                Message(role=Role.SYSTEM, content="You are a concise model connectivity test assistant."),
                Message(role=Role.USER, content=prompt),
            ]
            async for chunk in client.astream(messages):
                text = str(chunk.content or "")
                if text:
                    final_text += text
                    yield _sse({"type": "delta", "content": text})
            if preview is None:
                await update_model_health(model_id, tenant_id, "healthy", "")
            yield _sse({"type": "done", "message": final_text or "模型连接测试成功。"})
        except ModelConfigError as exc:
            if preview is None:
                await update_model_health(model_id, tenant_id, "failed", str(exc))
            yield _sse({"type": "error", "message": str(exc)})
        except Exception as exc:
            log_print(f"[api.endpoints.models] model stream test failed: {exc}", flush=True)
            message = f"模型连接测试失败: {exc}"
            if preview is None:
                await update_model_health(model_id, tenant_id, "failed", message)
            yield _sse({"type": "error", "message": message})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/models/{model_id}/test")
async def model_test(
    model_id: str,
    payload: Optional[ModelTestPayload] = None,
    principal: ApiPrincipal = Depends(require_api_principal),
) -> dict[str, Any]:
    tenant_id = _scoped_tenant(payload.tenant_id if payload else "", principal)
    prompt = (payload.prompt if payload else "") or "请用一句话回复当前模型连接测试。"
    try:
        client = await get_llm_client_by_model_id(
            model_id,
            tenant_id=tenant_id,
            streaming=False,
            intent="chat",
            stage="model_connectivity_test",
            output_spec={"tenant_id": tenant_id, "model_id": model_id},
        )
        response = await client.ainvoke(
            [
                Message(role=Role.SYSTEM, content="You are a concise model connectivity test assistant."),
                Message(role=Role.USER, content=prompt),
            ],
        )
        await update_model_health(model_id, tenant_id, "healthy", "")
        return {"code": 0, "data": {"success": True, "status": "healthy", "message": str(response.content or "")}}
    except ModelConfigError as exc:
        await update_model_health(model_id, tenant_id, "failed", str(exc))
        return {"code": 0, "data": {"success": False, "status": "failed", "message": str(exc)}}
    except Exception as exc:
        log_print(f"[api.endpoints.models] model test failed: {exc}", flush=True)
        message = f"模型连接测试失败: {exc}"
        await update_model_health(model_id, tenant_id, "failed", message)
        return {"code": 0, "data": {"success": False, "status": "failed", "message": message}}


@router.post("/models/{model_id}/test-image")
async def image_model_test(
    model_id: str,
    payload: Optional[ImageModelTestPayload] = None,
    principal: ApiPrincipal = Depends(require_api_principal),
) -> dict[str, Any]:
    tenant_id = _scoped_tenant(payload.tenant_id if payload else "", principal)
    prompt = (payload.prompt if payload else "") or "生成一张简洁的科技感封面背景，不要文字。"
    size = (payload.size if payload else None) or None
    try:
        result = await generate_image_asset(
            prompt=prompt,
            user_id="admin_model_test",
            size=size,
            output_spec={"tenant_id": tenant_id, "image_model_id": model_id},
            file_prefix="model_test_image",
        )
        await update_model_health(model_id, tenant_id, "healthy", "")
        return {
            "code": 0,
            "data": {
                "success": True,
                "status": "healthy",
                "image_url": str(result.get("image_url") or ""),
                "object_path": str(result.get("object_path") or ""),
                "request_id": str(result.get("request_id") or ""),
                "model_source": str(result.get("model_source") or ""),
                "provider_type": str(result.get("provider_type") or ""),
                "runtime_kind": str(result.get("runtime_kind") or ""),
            },
        }
    except Exception as exc:
        log_print(f"[api.endpoints.models] image model test failed: {exc}", flush=True)
        message = f"图片模型连接测试失败: {exc}"
        await update_model_health(model_id, tenant_id, "failed", message)
        return {"code": 0, "data": {"success": False, "status": "failed", "message": message}}


@router.post("/models/{model_id}/test-vision")
async def model_vision_test(
    model_id: str,
    payload: Optional[ModelTestPayload] = None,
    principal: ApiPrincipal = Depends(require_api_principal),
) -> dict[str, Any]:
    """Probe whether the model really accepts image input.

    Restored by the D7 audit: admin-api's "enable vision" toggle calls this
    endpoint, but 7140ef24 dropped it from the merge.
    """
    if principal.kind != "admin_service":
        raise HTTPException(status_code=403, detail="Admin model testing is required")
    tenant_id = resolve_tenant_id(payload.tenant_id if payload else "")
    try:
        supported, answer = await probe_model_vision(model_id, tenant_id)
        return {"code": 0, "data": {"supported": supported, "answer": answer}}
    except Exception:
        # A failed image probe must not downgrade a successful text connectivity test.
        return {"code": 0, "data": {"supported": False, "answer": ""}}


def _sse(event: dict[str, object]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
