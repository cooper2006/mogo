"""Effective DSH plugin declarations for one tenant and one user."""

from __future__ import annotations

from typing import Any

from app.core.db import get_db
from app.execution_isolation import ExecutionTarget, route_plugin
from app.product.resource_access import filter_allowed_resource_ids

from .plugin_placement import deferred_tool_contracts


class MongoPluginCatalog:
    async def list_enabled(self, tenant_id: str, user_id: str) -> tuple[dict[str, Any], ...]:
        rows = await get_db().dsh_plugin_installations.find({
            "tenant_id": tenant_id,
            "$or": [{"enabled": True}, {"owner_user_id": ""}],
            "owner_user_id": {"$in": ["", user_id]},
            "engine": "dsh",
        }).sort([("owner_user_id", 1), ("name", 1)]).to_list(length=None)
        organization_rows = [row for row in rows if not row.get("owner_user_id")]
        allowed_ids = await filter_allowed_resource_ids(
            "plugin", main_id=tenant_id, user_id=user_id,
            resource_ids=(str(row["_id"]) for row in organization_rows),
        ) if user_id else {str(row["_id"]) for row in organization_rows}
        denied_names = {
            str(row.get("name") or "") for row in organization_rows
            if str(row["_id"]) not in allowed_ids
        }
        effective: dict[str, dict[str, Any]] = {}
        for row in rows:
            if route_plugin(row) is not ExecutionTarget.PLUGIN_RUNTIME_CONTAINER:
                continue
            name = str(row.get("name") or "")
            if not name or not row.get("enabled", True) or name in denied_names or (
                not row.get("owner_user_id") and str(row["_id"]) not in allowed_ids
            ):
                continue
            # A user's own version takes precedence over the tenant default.
            effective[name] = {
                "installation_id": str(row["_id"]),
                "name": name,
                "version": str(row.get("version") or ""),
                "spec": str(row.get("spec") or ""),
                **({"registry": str(row["registry"])} if row.get("registry") else {}),
                "source_scope": "personal" if row.get("owner_user_id") else "organization",
                "tool_names": list(row.get("tool_names") or []),
                # Only present when the installation has evaluated contracts;
                # legacy rows keep the exact pre-upgrade declaration shape.
                **({"deferred_tool_contracts": deferred_tool_contracts(
                    (row.get("availability") or {}).get("capabilities") or {},
                    list(row.get("tool_names") or []),
                )} if ((row.get("availability") or {}).get("capabilities") or {}).get("toolContracts") else {}),
                **_surface(row),
                **({"archive_id": row["archive_id"], "archive_digest": row["archive_digest"]}
                   if row.get("archive_id") else {}),
            }
        return tuple(effective[name] for name in sorted(effective))

def _surface(row: dict[str, Any]) -> dict[str, Any]:
    """Browser surface declarations the plugin runtime enforces for its panel."""
    capabilities = (row.get("availability") or {}).get("capabilities") or {}
    return {
        "web_routes": [
            {"kind": str(item.get("kind") or ""), "path": str(item.get("path") or "")}
            for item in capabilities.get("webRoutes") or []
            if isinstance(item, dict) and item.get("kind") in {"exact", "prefix"}
            and isinstance(item.get("path"), str)
        ],
        "client_modules": [
            {"id": str(item.get("id") or ""), "rev": str(item.get("rev") or "")}
            for item in capabilities.get("clientModules") or []
            if isinstance(item, dict) and item.get("id")
        ],
        "remote_endpoints": [
            str(item) for item in capabilities.get("remoteEndpoints") or []
            if isinstance(item, str) and item
        ],
    }


def plugin_versions(plugins: tuple[dict[str, Any], ...]) -> tuple[str, ...]:
    return tuple(
        f"{item['source_scope']}:{item['name']}@{item['version']}:{item['spec']}:{item.get('registry', '')}:{item.get('archive_digest', '')}:{','.join(item.get('tool_names') or [])}"
        for item in plugins
    )
