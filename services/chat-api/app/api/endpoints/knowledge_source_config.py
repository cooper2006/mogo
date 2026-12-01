from __future__ import annotations
from app.core.tenant import resolve_tenant_id

from fastapi import APIRouter, Header

from app.api.endpoints.auth import _resolve_session_user
from app.enterprise_capabilities.knowledge_source.config import get_knowledge_source

router = APIRouter()


@router.get("/knowledge/source/current")
async def current_knowledge_source(
    authorization: str | None = Header(default=None),
    accept_language: str | None = Header(default=None),
) -> dict[str, str]:
    resolved = await _resolve_session_user(authorization)
    tenant_id = resolve_tenant_id(resolved.get("tenant_id") or resolved.get("user", {}).get("tenant_id"))
    source = await get_knowledge_source(tenant_id)
    mode = str(source.get("mode") or "movo")
    language = (accept_language or "zh").split(",", 1)[0].split(";", 1)[0].strip().lower()
    default_name = "MOGO Knowledge Base" if language.startswith("en") else "MOGO 知识库"
    display_name = default_name if mode == "movo" else str(source.get("displayName") or default_name)
    return {"mode": mode, "displayName": display_name}
