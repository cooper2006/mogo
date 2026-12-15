from __future__ import annotations

import datetime
import uuid
from typing import Any

from app.core.db import get_db
from app.repositories.model_repository import encrypt_secret, mask_secret
from app.services.external_search_provider import PROVIDERS, ExternalSearchConfigError, normalized_config, test_provider
from app.services.outbound_url import validate_public_http_url


COLLECTION = "external_search_configs"


def setup_provider_catalog() -> list[dict[str, str]]:
    return [
        {
            "id": provider,
            "name": str(meta["label"]),
            "description": str(meta["description"]),
            "defaultEndpoint": str(meta["endpoint"]),
            "defaultBaseUrl": str(meta["base_url"]),
        }
        for provider, meta in PROVIDERS.items()
    ]


async def test_setup_search(payload: dict[str, Any]) -> list[dict[str, str]]:
    provider = str(payload.get("provider") or "").strip()
    config = normalized_config(
        provider,
        api_key=str(payload.get("apiKey") or ""),
        endpoint=str(payload.get("endpoint") or ""),
        base_url=str(payload.get("baseUrl") or ""),
        model=str(payload.get("model") or ""),
    )
    try:
        for url in (config["endpoint"], config["base_url"]):
            if url:
                validate_public_http_url(url)
    except ValueError as exc:
        raise ExternalSearchConfigError(str(exc)) from exc
    return await test_provider(provider, config, str(payload.get("query") or ""))


test_setup_search.__test__ = False


async def save_setup_search(payload: dict[str, Any], tenant_id: str) -> None:
    provider = str(payload.get("provider") or "").strip()
    config = normalized_config(
        provider,
        api_key=str(payload.get("apiKey") or ""),
        endpoint=str(payload.get("endpoint") or ""),
        base_url=str(payload.get("baseUrl") or ""),
        model=str(payload.get("model") or ""),
    )
    now = datetime.datetime.now(datetime.timezone.utc)
    await get_db()[COLLECTION].update_one(
        {"tenant_id": tenant_id, "provider": provider},
        {
            "$set": {
                "enabled": True,
                "is_default": True,
                "priority": int(PROVIDERS[provider]["priority"]),
                "config": {
                    "api_key_encrypted": encrypt_secret(config["api_key"]),
                    "api_key_masked": mask_secret(config["api_key"]),
                    "endpoint": config["endpoint"],
                    "base_url": config["base_url"],
                    "model": config["model"],
                },
                "health_status": "healthy",
                "last_error": "",
                "last_test_at": now,
                "updated_by": "setup",
                "updated_at": now,
            },
            "$setOnInsert": {
                "_id": uuid.uuid4().hex,
                "tenant_id": tenant_id,
                "provider": provider,
                "created_at": now,
            },
        },
        upsert=True,
    )
