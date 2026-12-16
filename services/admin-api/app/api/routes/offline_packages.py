"""Admin access to the sandbox dependency package inventory."""

from __future__ import annotations

import json
import os

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.operations_access import get_system_operator
from app.core.http_limits import read_bounded
from app.services.offline_package_associations import attach_skill_names


router = APIRouter()


def _connection() -> tuple[str, dict[str, str]]:
    base = os.environ.get("MOGO_SANDBOX_MANAGER_URL", "").strip().rstrip("/")
    token = os.environ.get("MOGO_SANDBOX_MANAGER_TOKEN", "")
    if not base or not token:
        raise HTTPException(status_code=503, detail="sandbox_manager_unavailable")
    return base, {"Authorization": f"Bearer {token}"}


def _json(method: str, path: str, body: dict | None = None) -> dict:
    base, headers = _connection()
    try:
        with httpx.Client(timeout=30, trust_env=False) as client:
            with client.stream(method, f"{base}/v1/offline-packages{path}", headers=headers, json=body) as response:
                response.raise_for_status()
                return json.loads(read_bounded(response, limit=8 * 1024 * 1024))
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="offline_package_store_unavailable") from exc


async def _read_bounded_async(response: httpx.Response, *, limit: int = 2 * 1024 * 1024) -> bytes:
    chunks: list[bytes] = []
    total = 0
    async for chunk in response.aiter_bytes():
        total += len(chunk)
        if total > limit:
            raise ValueError("upstream response body exceeds size limit")
        chunks.append(chunk)
    return b"".join(chunks)


class OfflineMode(BaseModel):
    offlineOnly: bool


@router.get("")
async def inventory(operator: dict = Depends(get_system_operator)) -> dict:
    return await attach_skill_names(_json("GET", ""), str(operator.get("tenant_id") or ""))


@router.put("/mode")
async def mode(value: OfflineMode, operator: dict = Depends(get_system_operator)) -> dict:
    return await attach_skill_names(_json("PUT", "/mode", value.model_dump()), str(operator.get("tenant_id") or ""))


@router.get("/export")
def export(records: str = Query(default="", max_length=5000), _: dict = Depends(get_system_operator)) -> StreamingResponse:
    base, headers = _connection()
    client = httpx.Client(timeout=3600, trust_env=False)
    stream = client.stream("GET", f"{base}/v1/offline-packages/export", headers=headers,
                           params={"records": records} if records else None)
    try:
        response = stream.__enter__()
        # 062 FR-002 / 025 状态码透传：下游业务 4xx（如非法 records、镜像身份
        # 不可用）必须把状态码与 detail 原样回给客户端，不能吞成通用 503。
        if 400 <= response.status_code < 500:
            detail = "offline_package_export_rejected"
            try:
                payload = json.loads(read_bounded(response))
                if isinstance(payload, dict) and isinstance(payload.get("detail"), str):
                    detail = payload["detail"]
            except (ValueError, httpx.HTTPError):
                pass
            stream.__exit__(None, None, None)
            client.close()
            raise HTTPException(status_code=response.status_code, detail=detail)
        response.raise_for_status()
    except HTTPException:
        # 上面的 4xx 透传已自行清理流与客户端，避免重复关闭。
        raise
    except httpx.HTTPError as exc:
        stream.__exit__(None, None, None)
        client.close()
        raise HTTPException(status_code=503, detail="offline_package_store_unavailable") from exc

    def chunks():
        try:
            yield from response.iter_bytes()
        finally:
            stream.__exit__(None, None, None)
            client.close()

    return StreamingResponse(chunks(), media_type="application/zip", headers={
        "Content-Disposition": 'attachment; filename="movo-offline-packages.zip"',
    })


@router.post("/import")
async def import_archive(request: Request, operator: dict = Depends(get_system_operator)) -> dict:
    base, headers = _connection()
    try:
        async with httpx.AsyncClient(timeout=3600, trust_env=False) as client:
            async with client.stream("POST", f"{base}/v1/offline-packages/import", headers={**headers, "Content-Type": "application/octet-stream"},
                                     content=request.stream()) as response:
                if response.status_code == 400:
                    payload = json.loads(await _read_bounded_async(response))
                    raise HTTPException(status_code=400, detail=payload.get("detail", "invalid_package_archive"))
                response.raise_for_status()
                payload = json.loads(await _read_bounded_async(response, limit=8 * 1024 * 1024))
                return await attach_skill_names(payload, str(operator.get("tenant_id") or ""))
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="offline_package_store_unavailable") from exc
