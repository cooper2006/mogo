"""Deterministic compiler from mutable admin rows to an immutable profile."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from typing import Any
from collections.abc import Sequence

from .catalog import ModelCatalog, UnavailableModel
from .skills.selection import SelectedSkillError
from .models import RuntimeProfileSnapshot
from .tools import ToolProfileCompiler
from .skills import SkillProfileCompiler
from .plugins import MongoPluginCatalog, plugin_versions
from app.dsh_runtime.presentation_prompt import PRESENTATION_VERSION
from app.execution_isolation.runtime_policy import uses_on_demand_runtime

logger = logging.getLogger(__name__)


class ModelProfileCompiler:
    def __init__(
        self,
        catalog: ModelCatalog,
        tool_compiler: ToolProfileCompiler | None = None,
        skill_compiler: SkillProfileCompiler | None = None,
        model_access_policy: Any | None = None,
        plugin_catalog: MongoPluginCatalog | None = None,
        agent_presentation_resolver: Any | None = None,
    ) -> None:
        self._catalog = catalog
        self._tool_compiler = tool_compiler
        self._skill_compiler = skill_compiler
        self._model_access_policy = model_access_policy
        self._plugin_catalog = plugin_catalog
        self._agent_presentation_resolver = agent_presentation_resolver

    async def compile(
        self,
        *,
        tenant_id: str,
        user_id: str = "",
        model_instance_id: str | None = None,
        selected_plugin_id: str | None = None,
        conversation: bool = True,
        preferred_plugin_ids: Sequence[str] | None = None,
        disabled_tool_ids: Sequence[str] | None = None,
        selected_plugin_ids: Sequence[str] | None = None,
        local_workspace: bool = False,
        required_skill_id: str = "",
    ) -> RuntimeProfileSnapshot:
        """Compile a snapshot.

        ``selected_plugin_id`` / ``conversation`` default to the legacy full
        eager semantics; callers that do not pass them observe a byte-identical
        profile (FR-002 zero regression).

        ``preferred_plugin_ids`` 是 066 的插件偏好：``None`` 表示没有插件偏好（走上面
        的 065 语义）；空序列或非空序列都表示"存在偏好"，此时按并集放置。
        ``selected_plugin_ids`` 是 067 的本轮多选：与偏好 eager 取并集，不可见 id 剔除；
        ``None`` 与空序列都表示"本轮未声明"，走下面的 065 原路径。
        """
        authorized_model_id = model_instance_id
        if self._model_access_policy is not None and user_id:
            authorized_model_id = await self._model_access_policy.resolve_model_id(
                main_id=tenant_id,
                user_id=user_id,
                model_id=model_instance_id,
                capability="chat",
            )
        instance, provider = await self._catalog.resolve(tenant_id, authorized_model_id)
        self._validate(instance, provider, tenant_id)
        raw_capabilities = instance.get("capabilities", [])
        if isinstance(raw_capabilities, str):
            raw_capabilities = [raw_capabilities]
        capabilities = tuple(sorted({str(value) for value in raw_capabilities if str(value)}))
        async def compile_tools_and_skills():
            tools = await self._tool_compiler.compile(tenant_id=tenant_id, user_id=user_id) if self._tool_compiler else ()
            if disabled_tool_ids:
                blocked = {str(item) for item in disabled_tool_ids if str(item)}
                # 只做减法（066 FR-021）：按外部工具 id 或工具名匹配，匹配不上就不影响。
                tools = tuple(
                    item
                    for item in tools
                    if str(getattr(item, "external_tool_id", "")) not in blocked
                    and str(getattr(item, "name", "")) not in blocked
                )
            skills = await self._skill_compiler.compile(
                tenant_id=tenant_id, user_id=user_id, tools=tools,
                **({"required_skill_id": required_skill_id} if required_skill_id else {}),
            ) if self._skill_compiler else None
            if required_skill_id and not (skills and any(s.source_id == required_skill_id for s in skills.skills)):
                raise SelectedSkillError()
            return tools, skills

        async def load_plugins():
            return await self._plugin_catalog.list_enabled(tenant_id, user_id) if self._plugin_catalog else ()

        (tools, skill_profile), all_plugins = await asyncio.gather(compile_tools_and_skills(), load_plugins())
        on_demand = bool(user_id) and await uses_on_demand_runtime()
        # 067 FR-002 / FR-009：本轮多选先收敛到可见插件集合，不可见即静默剔除
        # （单值 ``selected_plugin_id`` 的 065 严格语义保持不变）。
        requested_plugin_ids = {str(item) for item in (selected_plugin_ids or ()) if str(item)}
        available_plugin_ids = {
            str(plugin.get("installation_id") or "") for plugin in all_plugins
        }
        explicit_plugin_ids = requested_plugin_ids & available_plugin_ids
        explicit_plugin_ids.discard("")
        # 067 T-003：剔除项不报 4xx（FR-009），但必须留下结构化日志，否则线上
        # 「选了却没生效」无从排查。
        pruned_plugin_ids = requested_plugin_ids - available_plugin_ids
        if pruned_plugin_ids:
            logger.warning(
                "turn capability selection pruned invisible plugins",
                extra={
                    "event": "capability_selection.plugin_pruned",
                    "tenant_id": tenant_id,
                    "user_id": user_id,
                    "requested_count": len(requested_plugin_ids),
                    "pruned_count": len(pruned_plugin_ids),
                    "pruned_ids": sorted(pruned_plugin_ids)[:10],
                },
            )
        selected_plugin = None
        if selected_plugin_id:
            selected_plugin = next(
                (p for p in all_plugins if p.get("installation_id") == selected_plugin_id), None,
            )
            if selected_plugin is None:
                raise PermissionError("Selected plugin is unavailable")
        # Legacy / off mode: every enabled plugin stays resident. No deferred
        # declarations are published and the extra supply field is stripped so
        # the produced snapshot is field-for-field identical to pre-upgrade.
        deferred_plugins: tuple[dict[str, Any], ...] = ()
        plugins = all_plugins
        placement = "legacy"
        if on_demand and conversation and (
            preferred_plugin_ids is not None or bool(explicit_plugin_ids)
        ):
            # 066 FR-025 / Q7：常驻 = 偏好 eager ∪ 本轮显式选中，其余按需拉起。
            # 067 FR-002：本轮多选同口径；不可见 id 已在上面剔除，不进常驻集合。
            resident_ids = {str(item) for item in (preferred_plugin_ids or ()) if str(item)}
            resident_ids.update(explicit_plugin_ids)
            if selected_plugin is not None:
                resident_ids.add(str(selected_plugin.get("installation_id") or ""))
            resident: list[dict[str, Any]] = []
            pending: list[dict[str, Any]] = []
            for plugin in all_plugins:
                in_resident = str(plugin.get("installation_id") or "") in resident_ids
                (resident if in_resident else pending).append(plugin)
            plugins = tuple(resident)
            deferred_plugins = tuple(
                {**plugin, "deferred_tool_contracts": plugin.get("deferred_tool_contracts") or ()}
                for plugin in pending
            )
            placement = "deferred" if deferred_plugins else "legacy"
        elif on_demand and conversation:
            if selected_plugin is not None:
                plugins = (selected_plugin,)
            else:
                deferred_plugins = tuple(
                    {**plugin, "deferred_tool_contracts": plugin.get("deferred_tool_contracts") or ()}
                    for plugin in all_plugins
                )
                plugins = ()
                placement = "deferred"
        plugins = tuple(
            {key: value for key, value in plugin.items()
             if key not in {"standalone_ui_candidate", "deferred_tool_contracts"}}
            for plugin in plugins
        )
        deferred_plugins = tuple(
            {key: value for key, value in plugin.items() if key != "standalone_ui_candidate"}
            for plugin in deferred_plugins
        )
        presentation = await self._agent_presentation_resolver(tenant_id) if self._agent_presentation_resolver else None
        payload: dict[str, Any] = {
            "schema_version": "askai.runtime-profile.v1",
            "presentation_version": PRESENTATION_VERSION,
            "tenant_id": tenant_id,
            "subject_user_id": user_id,
            "model_source_tenant_id": self._source_tenant_id(instance),
            "model_instance_id": str(instance.get("_id")),
            "provider_id": str(provider.get("_id")),
            "provider_type": str(provider.get("provider_type") or "openai_compatible"),
            "provider_name": str(provider.get("name") or provider.get("code") or "model-provider"),
            "model_name": str(instance.get("model_name") or "").strip(),
            "display_name": str(instance.get("display_name") or instance.get("model_name") or "").strip(),
            "capabilities": capabilities,
            "context_window": int(instance.get("max_context_tokens") or 0),
            "max_output_tokens": int((instance.get("settings") or {}).get("max_output_tokens") or 0),
            "tool_versions": tuple(item.version for item in tools),
            "tools": tuple(item.model_dump(mode="json") for item in tools),
            "skills": tuple(item.model_dump(mode="json") for item in (skill_profile.skills if skill_profile else ())),
            "writing_styles": tuple(item.model_dump(mode="json") for item in (skill_profile.writing_styles if skill_profile else ())),
            "skill_versions": tuple(item.version for item in (skill_profile.skills if skill_profile else ())),
            "workflow_versions": tuple(
                item.version for item in (skill_profile.skills if skill_profile else ()) if item.kind == "workflow"
            ),
        }
        if plugins:
            payload["plugins"] = plugins
            payload["plugin_versions"] = plugin_versions(plugins)
        if deferred_plugins:
            payload["deferred_plugins"] = deferred_plugins
            payload["runtime_placement"] = placement
        if presentation:
            agent_name = str(presentation.get("name") or "").strip()
            if agent_name:
                payload["agent_name"] = agent_name[:80]
        content_hash = self.content_hash(payload)
        return RuntimeProfileSnapshot(
            **payload,
            content_hash=content_hash,
            profile_version=f"rp-{content_hash[:24]}",
        )

    @staticmethod
    def content_hash(payload: dict[str, Any]) -> str:
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _source_tenant_id(instance: dict[str, Any]) -> str:
        """模型实例的归属租户：mogo 文档字段为 ``tenant_id``，上游旧形状为 ``main_id``。"""
        return str(instance.get("tenant_id") or instance.get("main_id") or "")

    @classmethod
    def _validate(cls, instance: dict[str, Any], provider: dict[str, Any], tenant_id: str) -> None:
        if cls._source_tenant_id(instance) != tenant_id:
            raise ValueError("cross-tenant model access is forbidden")
        if instance.get("status") != "active":
            raise ValueError("model instance is disabled")
        if provider.get("status", "active") != "active":
            raise ValueError("model provider is disabled")
        raw_capabilities = instance.get("capabilities", [])
        if isinstance(raw_capabilities, str):
            raw_capabilities = [raw_capabilities]
        capabilities = {str(value) for value in raw_capabilities}
        if not capabilities.intersection({"chat", "text"}):
            raise ValueError("model instance has no chat capability")
        if not str(instance.get("model_name") or "").strip():
            raise ValueError("model name is empty")
