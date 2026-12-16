from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any

from fastapi import HTTPException, status

from app.security.service_token import service_token_headers
from app.core.config import settings
from app.core.http_limits import open_no_redirect_url, read_bounded
from app.core.legacy_error_messages import backend_unavailable


def install_organization_skill_zip(*, tenant_id: str, filename: str, content: bytes, confirm_replace: bool = False) -> dict[str, Any]:
    boundary = f"mogo-skill-{uuid.uuid4().hex}"
    safe_name = str(filename or "skill.zip").replace('"', "_").replace("\r", "_").replace("\n", "_")
    body = b"".join([
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{safe_name}"\r\n'.encode(),
        b"Content-Type: application/zip\r\n\r\n",
        content,
        f"\r\n--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="confirmReplace"\r\n\r\n',
        (b"true" if confirm_replace else b"false"),
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    base_url = str(settings.backend_base_url or "http://127.0.0.1:8000").rstrip("/")
    query = urllib.parse.urlencode({"tenantId": tenant_id})
    request = urllib.request.Request(
        f"{base_url}/api/v1/organization-skills/install-zip?{query}",
        data=body,
        headers={
            "Accept": "application/json",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            **service_token_headers(settings.backend_service_token),
        },
        method="POST",
    )
    try:
        with open_no_redirect_url(request, timeout=300) as response:
            payload = json.loads(read_bounded(response).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = read_bounded(exc).decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("detail") or raw
        except json.JSONDecodeError:
            detail = raw or str(exc)
        raise HTTPException(status_code=exc.code, detail=detail) from exc
    except urllib.error.URLError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=backend_unavailable(exc.reason)) from exc
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise HTTPException(status_code=502, detail="ZIP 安装服务返回了无效结果")
    return data


def organization_skill_dependency_status(*, main_id: str, skill_id: str) -> dict[str, Any]:
    return _organization_skill_dependency_request(main_id=main_id, skill_id=skill_id, action="dependency-status", method="GET")


def retry_organization_skill_dependency(*, main_id: str, skill_id: str) -> dict[str, Any]:
    return _organization_skill_dependency_request(main_id=main_id, skill_id=skill_id, action="dependency-retry", method="POST")


def _organization_skill_dependency_request(*, main_id: str, skill_id: str, action: str, method: str) -> dict[str, Any]:
    base_url = str(settings.backend_base_url or "http://127.0.0.1:8000").rstrip("/")
    query = urllib.parse.urlencode({"mainId": main_id})
    request = urllib.request.Request(
        f"{base_url}/api/v1/organization-skills/{urllib.parse.quote(skill_id, safe='')}/{action}?{query}",
        headers={"X-MOVO-Service-Token": settings.backend_service_token},
        method=method,
    )
    try:
        with open_no_redirect_url(request, timeout=10) as response:
            payload = json.loads(read_bounded(response).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise HTTPException(status_code=exc.code, detail="Skill dependency status unavailable") from exc
    except (urllib.error.URLError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=backend_unavailable(str(exc))) from exc
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise HTTPException(status_code=502, detail="Skill dependency status unavailable")
    return data
