"""Admin-only proxy for tenant DSH plugin installations."""

from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.parse
import urllib.request
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.api.deps import get_current_admin_user
from app.core.config import settings
from app.core.http_limits import open_no_redirect_url, read_bounded

router = APIRouter()


class InstallRequest(BaseModel):
    spec: str = Field(min_length=1, max_length=500)


class EnabledRequest(BaseModel):
    enabled: bool


def _forward(method: str, path: str, tenant_id: str, body: dict | None = None):
    base = str(settings.backend_base_url).rstrip("/")
    url = f"{base}/api/v1/dsh-plugins/organization{path}?{urllib.parse.urlencode({'tenantId': tenant_id})}"
    headers = {"Accept": "application/json", "X-MOGO-Service-Token": settings.backend_service_token}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with open_no_redirect_url(request, timeout=330) as response:
            return json.loads(read_bounded(response).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(read_bounded(exc).decode("utf-8")).get("detail", "plugin_request_failed")
        except (ValueError, AttributeError, UnicodeDecodeError):
            detail = "plugin_request_failed"
        raise HTTPException(status_code=exc.code, detail=detail) from exc
    except urllib.error.URLError as exc:
        raise HTTPException(status_code=502, detail="plugin_service_unavailable") from exc


def _forward_upload(tenant_id: str, filename: str, content: bytes):
    boundary = uuid.uuid4().hex
    safe_name = filename.replace('"', '').replace('\r', '').replace('\n', '')
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{safe_name}"\r\n'
        'Content-Type: application/gzip\r\n\r\n'
    ).encode() + content + f'\r\n--{boundary}--\r\n'.encode()
    base = str(settings.backend_base_url).rstrip("/")
    url = f"{base}/api/v1/dsh-plugins/organization/upload?{urllib.parse.urlencode({'tenantId': tenant_id})}"
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "Accept": "application/json",
        "X-MOGO-Service-Token": settings.backend_service_token,
        "Content-Type": f"multipart/form-data; boundary={boundary}",
    })
    try:
        with open_no_redirect_url(request, timeout=330) as response:
            return json.loads(read_bounded(response).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(read_bounded(exc).decode("utf-8")).get("detail", "plugin_request_failed")
        except (ValueError, AttributeError, UnicodeDecodeError):
            detail = "plugin_request_failed"
        raise HTTPException(status_code=exc.code, detail=detail) from exc
    except urllib.error.URLError as exc:
        raise HTTPException(status_code=502, detail="plugin_service_unavailable") from exc


@router.get("")
async def list_plugins(admin=Depends(get_current_admin_user)):
    result = await asyncio.to_thread(_forward, "GET", "", str(admin["tenant_id"]))
    ids = admin.get("_limits", {}).get("dsh-plugins")
    if ids is not None:
        allowed = {str(i) for i in ids}
        result["data"] = [item for item in result["data"] if item["id"] in allowed]
    return result


async def _record_creator(result, admin):
    from app.core.db import get_db
    from app.core.ids import is_valid_backend_id, to_backend_id

    identity = (result.get("data") or {}).get("id")
    if identity and is_valid_backend_id(identity) and admin.get("_id"):
        await get_db().dsh_plugin_installations.update_one(
            {"_id": to_backend_id(identity), "tenant_id": admin["tenant_id"], "owner_user_id": "",
             "engine": "dsh", "admin_owner_id": {"$exists": False}},
            {"$set": {"admin_owner_id": str(admin["_id"])}},
        )
    return result


@router.post("/install")
async def install_plugin(body: InstallRequest, admin=Depends(get_current_admin_user)):
    result = await asyncio.to_thread(_forward, "POST", "/install", str(admin["tenant_id"]), body.model_dump())
    return await _record_creator(result, admin)


@router.post("/preflight")
async def preflight_plugin(body: InstallRequest, admin=Depends(get_current_admin_user)):
    return await asyncio.to_thread(_forward, "POST", "/preflight", str(admin["tenant_id"]), body.model_dump())


@router.post("/upload")
async def upload_plugin(file: UploadFile = File(...), admin=Depends(get_current_admin_user)):
    chunks = []
    total = 0
    while chunk := await file.read(1024 * 1024):
        total += len(chunk)
        if total > 100 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Plugin archive exceeds 100 MiB")
        chunks.append(chunk)
    result = await asyncio.to_thread(_forward_upload, str(admin["tenant_id"]), file.filename or "plugin.tgz", b"".join(chunks))
    return await _record_creator(result, admin)


@router.post("/{plugin_id}/verify")
async def verify_plugin(plugin_id: str, admin=Depends(get_current_admin_user)):
    return await asyncio.to_thread(_forward, "POST", f"/{urllib.parse.quote(plugin_id, safe='')}/verify", str(admin["tenant_id"]))


@router.patch("/{plugin_id}/enabled")
async def set_enabled(plugin_id: str, body: EnabledRequest, admin=Depends(get_current_admin_user)):
    return await asyncio.to_thread(_forward, "PATCH", f"/{urllib.parse.quote(plugin_id, safe='')}/enabled", str(admin["tenant_id"]), body.model_dump())


@router.delete("/{plugin_id}")
async def remove_plugin(plugin_id: str, admin=Depends(get_current_admin_user)):
    return await asyncio.to_thread(_forward, "DELETE", f"/{urllib.parse.quote(plugin_id, safe='')}", str(admin["tenant_id"]))
