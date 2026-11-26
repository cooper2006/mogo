"""Separate declared plugin capabilities from their on-demand execution."""

from __future__ import annotations

from collections.abc import Mapping


# Native DSH Code / MOGO enterprise tools a deferred plugin may never shadow.
# Kept in lockstep with the host's official-host/tool-name-policy.mjs
# DSH_CODE_RESERVED_TOOL_NAMES (verified 2026-11-26, T006).
RESERVED_TOOL_NAMES = frozenset("""
    bash read write edit glob grep job_output job_list job_kill skill
    ask_user_question web_search web_fetch read_image present todo_write get_goal
    create_goal update_goal send_message interrupt_agent list_agents workflow ralph
    exit_plan_mode subagent subagent_fork run_code
""".split())


def deferred_tool_contracts(
    capabilities: Mapping[str, object],
    names: list[str] | tuple[str, ...],
    requirements: Mapping[str, object] | None = None,
) -> list[dict[str, object]]:
    """Publish only verified unique contracts; never load a plugin to fill gaps.

    A contract is admitted only when its tool name is not reserved, exactly one
    declared contract matches it, and both description and schema are present
    with the right types.  Ambiguous or malformed contracts are dropped instead
    of guessed — a deferred tool must never resolve to the wrong plugin.
    """
    del requirements  # MOGO 暂无 tool_requirements 对应的按工具配置；保留参数以对齐 movo 契约
    raw = capabilities.get("toolContracts") or []
    if not isinstance(raw, (list, tuple)):
        return []
    contracts = [item for item in raw if isinstance(item, dict)]
    result: list[dict[str, object]] = []
    for name in names:
        if name in RESERVED_TOOL_NAMES:
            continue
        matches = [item for item in contracts if item.get("name") == name]
        if (len(matches) == 1
                and isinstance(matches[0].get("description"), str)
                and bool(matches[0]["description"].strip())
                and isinstance(matches[0].get("schema"), dict)):
            result.append({
                "name": name,
                "description": matches[0]["description"],
                "schema": matches[0]["schema"],
            })
    return result
