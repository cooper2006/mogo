from __future__ import annotations
from app.core.tenant import DEFAULT_TENANT_ID, resolve_tenant_id

from typing import Any

from app.core.db import get_db
from app.llm.configured_models import decrypt_secret


COLLECTION = "page_collection_settings"


async def resolve_firecrawl_api_key(tenant_id: str) -> str:
    resolved_tenant_id = resolve_tenant_id(tenant_id)
    db = get_db()
    for candidate_tenant_id in ([resolved_tenant_id, DEFAULT_TENANT_ID] if resolved_tenant_id != DEFAULT_TENANT_ID else [DEFAULT_TENANT_ID]):
        doc = await db[COLLECTION].find_one({"tenant_id": candidate_tenant_id, "provider": "firecrawl", "enabled": True})
        if not doc:
            continue
        config = doc.get("config") if isinstance(doc.get("config"), dict) else {}
        encrypted = str((config or {}).get("api_key_encrypted") or "")
        return decrypt_secret(encrypted) if encrypted else ""
    return ""


def serialize_firecrawl_config(doc: dict[str, Any] | None) -> dict[str, Any]:
    config = doc.get("config") if isinstance((doc or {}).get("config"), dict) else {}
    return {
        "provider": "firecrawl",
        "label": "Firecrawl",
        "enabled": bool((doc or {}).get("enabled", False)),
        "apiKeyMasked": str((config or {}).get("api_key_masked") or ""),
        "updatedAt": (doc or {}).get("updated_at"),
    }
