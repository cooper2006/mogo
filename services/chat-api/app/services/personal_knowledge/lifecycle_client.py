from __future__ import annotations

import urllib.parse

from typing import Any

import httpx
from fastapi import UploadFile

from app.core.config import get_settings
from app.core.http_limits import read_bounded_json_async, read_bounded_text_async
from app.security.service_token import service_token_headers
from app.services.personal_knowledge.errors import KnowledgeLifecycleError


class KnowledgeLifecycleClient:
    async def upload(
        self, *, tenant_id: str, owner_user_id: str, resource_id: str,
        file: UploadFile, name: str, description: str, tags: list[str],
        replace_existing: bool = False,
    ) -> dict[str, Any]:
        settings = get_settings()
        headers = service_token_headers(str(settings.ADMIN_BACKEND_SERVICE_TOKEN or ""))
        data = {
            "tenantId": tenant_id,
            "ownerUserId": owner_user_id,
            "resourceId": resource_id,
            "name": name,
            "description": description,
            "tags": ",".join(tags),
            "replaceExisting": "true" if replace_existing else "false",
        }
        files = {"file": (file.filename or "document", file.file, file.content_type or "application/octet-stream")}
        base_url = str(settings.ADMIN_API_BASE_URL or "http://127.0.0.1:8100").rstrip("/")
        async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=10.0)) as client:
            async with client.stream(
                "POST",
                f"{base_url}/api/v1/internal/personal-knowledge/documents",
                data=data, files=files, headers=headers,
            ) as response:
                if response.status_code >= 400:
                    raise KnowledgeLifecycleError(
                        response.status_code,
                        await read_bounded_text_async(response, limit=500),
                        action="upload",
                    )
                payload = await read_bounded_json_async(response)
        return payload.get("data", payload) if isinstance(payload, dict) else {}

    async def action(self, *, action: str, tenant_id: str, owner_user_id: str, resource_id: str) -> dict[str, Any]:
        settings = get_settings()
        base_url = str(settings.ADMIN_API_BASE_URL or "http://127.0.0.1:8100").rstrip("/")
        async with httpx.AsyncClient(timeout=120) as client:
            async with client.stream(
                "POST",
                f"{base_url}/api/v1/internal/personal-knowledge/"
                f"{urllib.parse.quote(str(resource_id), safe='')}/{urllib.parse.quote(str(action), safe='')}",
                json={"tenantId": tenant_id, "ownerUserId": owner_user_id},
                headers=service_token_headers(str(settings.ADMIN_BACKEND_SERVICE_TOKEN or "")),
            ) as response:
                if response.status_code >= 400:
                    raise KnowledgeLifecycleError(
                        response.status_code,
                        await read_bounded_text_async(response, limit=500),
                        action=action,
                    )
                payload = await read_bounded_json_async(response)
        return payload.get("data", payload) if isinstance(payload, dict) else {}


knowledge_lifecycle_client = KnowledgeLifecycleClient()
