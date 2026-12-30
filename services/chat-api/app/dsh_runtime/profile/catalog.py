"""Read-only model catalog boundary over ASKAI admin collections."""

from __future__ import annotations

from typing import Any, Protocol

from app.core.ids import is_valid_backend_id, to_backend_id, to_backend_id_strict

from app.core.db import get_db
from app.llm.configured_models import INSTANCE_COLLECTION, PROVIDER_COLLECTION
from app.llm.model_group_config import load_model_group


class UnavailableModel(ValueError):
    """A previously selected model can no longer execute chat turns."""


class ModelCatalog(Protocol):
    async def resolve(self, tenant_id: str, model_instance_id: str | None) -> tuple[dict[str, Any], dict[str, Any]]: ...


class MongoModelCatalog:
    async def resolve(
        self,
        tenant_id: str,
        model_instance_id: str | None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        db = get_db()
        if model_instance_id:
            try:
                identifier = to_backend_id_strict(model_instance_id)
            except ValueError as exc:
                raise UnavailableModel("model instance id is invalid") from exc
            instance = await db[INSTANCE_COLLECTION].find_one(
                {"_id": identifier, "tenant_id": tenant_id}
            )
        else:
            instance = await self._default_instance(db, tenant_id)
        if instance is None:
            raise UnavailableModel("no active chat model is available for this tenant")
        source_tenant = str(instance.get("tenant_id") or "")
        if source_tenant != tenant_id:
            raise ValueError("cross-tenant model access is forbidden")
        try:
            group = await load_model_group(instance)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        if group is not None and group.get("status") != "active":
            raise UnavailableModel("model group is disabled")
        provider = await db[PROVIDER_COLLECTION].find_one({"_id": instance.get("provider_id")})
        if provider is None:
            raise UnavailableModel("model provider does not exist")
        return dict(instance), dict(provider)

    async def _default_instance(self, db: Any, tenant_id: str) -> dict[str, Any] | None:
        return await db[INSTANCE_COLLECTION].find_one(
            {"tenant_id": tenant_id, "status": "active", "capabilities": "chat"},
            sort=[("priority", 1), ("updated_at", -1)],
        )
