"""Authorize explicit plugin invocations before choosing a Runtime profile."""

from __future__ import annotations

from .plugin_command_selection import PREFIX as COMMAND_PREFIX, require_plugin_command
from .plugin_skill_selection import PREFIX as SKILL_PREFIX, require_plugin_skill


async def selected_plugin_scope(
    tenant_id: str, user_id: str, skill_id: str | None = None, command_id: str | None = None,
) -> dict[str, str]:
    """Resolve a user-selected plugin skill/command into an installation id.

    Selection is authorization-gated: an unavailable or revoked plugin raises
    PermissionError instead of silently degrading to another plugin.  A result
    with no ``selected_plugin_id`` means nothing was explicitly selected.
    """
    if command_id and command_id.startswith(COMMAND_PREFIX):
        plugin, _ = await require_plugin_command(
            tenant_id=tenant_id, user_id=user_id, selected_id=command_id,
        )
        return {"selected_plugin_id": str(plugin["installation_id"])}
    if skill_id and skill_id.startswith(SKILL_PREFIX):
        plugin, _ = await require_plugin_skill(
            tenant_id=tenant_id, user_id=user_id, selected_id=skill_id,
        )
        return {"selected_plugin_id": str(plugin["installation_id"])}
    return {}
