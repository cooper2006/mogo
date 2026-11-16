from __future__ import annotations
from app.core.tenant import DEFAULT_TENANT_ID, resolve_tenant_id

from typing import Any

from app.core.config import get_settings
from app.core.db import get_db
from app.llm.configured_models import decrypt_secret


COLLECTION = "external_search_configs"
PROVIDER_PRIORITIES = {
    "deepseek": 5,
    "tavily": 10,
    "serper": 20,
    "serpapi": 30,
    "baidu_qianfan": 40,
    "volc_ark": 50,
    "claw_search": 60,
}
SUPPORTED_PROVIDERS = set(PROVIDER_PRIORITIES)


def _safe_config(doc: dict[str, Any]) -> dict[str, Any]:
    raw = doc.get("config")
    if not isinstance(raw, dict):
        raw = {}
    api_key = decrypt_secret(str(raw.get("api_key_encrypted") or "")) if raw.get("api_key_encrypted") else ""
    return {
        "provider": str(doc.get("provider") or "").strip(),
        "source": "admin_config",
        "api_key": api_key,
        "endpoint": str(raw.get("endpoint") or "").strip(),
        "base_url": str(raw.get("base_url") or "").strip(),
        "model": str(raw.get("model") or "").strip(),
    }


async def resolve_default_external_search_provider(tenant_id: str) -> dict[str, Any] | None:
    resolved_tenant_id = resolve_tenant_id(tenant_id)
    db = get_db()
    for candidate_tenant_id in ([resolved_tenant_id, DEFAULT_TENANT_ID] if resolved_tenant_id != DEFAULT_TENANT_ID else [DEFAULT_TENANT_ID]):
        enabled_docs = await db[COLLECTION].find(
            {"tenant_id": candidate_tenant_id, "enabled": True, "provider": {"$in": sorted(SUPPORTED_PROVIDERS)}},
        ).to_list(length=len(SUPPORTED_PROVIDERS))
        usable = [
            doc for doc in enabled_docs
            if isinstance(doc.get("config"), dict) and doc["config"].get("api_key_encrypted")
        ]
        if usable:
            selected = min(
                usable,
                key=lambda doc: (
                    not bool(doc.get("is_default")),
                    int(doc.get("priority") or PROVIDER_PRIORITIES[str(doc["provider"])]),
                    str(doc.get("provider") or ""),
                ),
            )
            return _safe_config(selected)
        if candidate_tenant_id == resolved_tenant_id and resolved_tenant_id != DEFAULT_TENANT_ID:
            # An organization's disabled selection must not inherit another
            # organization's default source (or its paid API credentials).
            if await has_saved_external_search_config(resolved_tenant_id):
                return None
    return None


async def has_saved_external_search_config(tenant_id: str) -> bool:
    """Once an organization manages search in Admin, never silently use host keys."""
    resolved_tenant_id = resolve_tenant_id(tenant_id)
    db = get_db()
    return bool(await db[COLLECTION].find_one({"tenant_id": resolved_tenant_id}, {"_id": 1}))


def env_external_search_config(provider: str) -> dict[str, Any] | None:
    settings = get_settings()
    token = str(provider or "").strip()
    if token == "tavily":
        api_key = str(getattr(settings, "TAVILY_API_KEY", "") or "").strip()
        if not api_key:
            return None
        return {"provider": token, "source": "env_fallback", "api_key": api_key}
    return None
