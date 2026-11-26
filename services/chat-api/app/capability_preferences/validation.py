"""偏好写入校验与能力目录（066 FR-004、FR-010、FR-015~FR-024）。

两条硬约束：

* **身份只来自令牌**：租户与用户由调用方从 ``ApiPrincipal`` 传入，本文档不解析
  任何外部自报身份（FR-030）。
* **只收窄、不扩面**：所有校验都是"偏好里的值必须落在服务端当前可见集合内"，
  可见集合本身由既有 catalog / 授权模块给出，偏好不参与授权判定（FR-022）。

校验器把每个依赖都做成可注入的回调，单测可以不碰数据库；生产默认实现才延迟导入
真实模块，避免把 DB 连接带进纯函数测试。
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from .document import (
    MEMORY_SCOPES,
    ONTOLOGY_SCOPE_SELECTED,
    PLUGIN_MODE_DEFERRED,
    PreferenceDocument,
    dump_preferences,
)

logger = logging.getLogger(__name__)

MEMORY_SCOPE_PERSONAL = MEMORY_SCOPES[0]
RUNTIME_MODE_ON_DEMAND = "on_demand"
RUNTIME_MODES = ("off", "on_demand", "forced")

#: 工具段唯一允许的键（FR-021：只有减法项）。
TOOL_SEGMENT_KEYS = frozenset({"disabled"})

PluginIdsProvider = Callable[[str, str], Awaitable[Sequence[str]]]
OntologyIdsProvider = Callable[[str, str], Awaitable[Sequence[str]]]
MemoryIdentityProvider = Callable[[str, str], Awaitable[Any]]
RuntimeModeProbe = Callable[[], Awaitable[str]]
EmployeeProbe = Callable[[str, str, str], Awaitable[Any]]
ModelProbe = Callable[[str, str], Awaitable[Any]]


class PreferenceValidationError(Exception):
    """写入被拒（统一 422）：越权、未可见、模式不一致、结构非法。"""

    status_code = 422

    def __init__(self, code: str, message: str, *, details: Mapping[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = dict(details or {})

    def as_detail(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "details": self.details}


@dataclass(frozen=True)
class CapabilityCatalog:
    """服务端计算的"该用户当前可选什么"（FR-004）。

    ``runtime_mode`` 与写入校验共用同一次探测结果（FR-024：不得各自缓存出不一致
    结论）。技能/知识库/工具的权威目录不在本服务（分别是技能目录、知识目录与
    工具注册表端点），故不在此重复计算。
    """

    plugins: tuple[str, ...] = ()
    ontologies: frozenset[str] = frozenset()
    memory_scopes: tuple[str, ...] = (MEMORY_SCOPE_PERSONAL,)
    runtime_mode: str = "off"

    def as_dict(self) -> dict[str, Any]:
        return {
            "plugins": list(self.plugins),
            "ontologies": sorted(self.ontologies),
            "memoryScopes": list(self.memory_scopes),
            "runtimeMode": self.runtime_mode,
        }


# ── 生产默认依赖（延迟导入，测试不触发） ──────────────────────────────────────


async def _default_plugin_ids(tenant_id: str, user_id: str) -> Sequence[str]:
    from app.dsh_runtime.profile.plugins import MongoPluginCatalog

    rows = await MongoPluginCatalog().list_enabled(tenant_id, user_id)
    return [str(row.get("installation_id") or "") for row in rows]


async def _default_ontology_ids(tenant_id: str, user_id: str) -> Sequence[str]:
    from app.services.ontology_permission import visible_ontology_ids

    return sorted(await visible_ontology_ids(tenant_id, user_id))


async def _default_memory_identity(tenant_id: str, user_id: str) -> Any:
    from app.memory.viewer import resolve_viewer_from_identity

    return await resolve_viewer_from_identity(tenant_id=tenant_id, user_id=user_id)


async def _default_runtime_mode() -> str:
    from app.execution_isolation.runtime_policy import uses_on_demand_runtime

    return RUNTIME_MODE_ON_DEMAND if await uses_on_demand_runtime() else "off"


async def _default_employee_probe(tenant_id: str, user_id: str, employee_id: str) -> Any:
    from app.employees.session_binding import resolve_bindable_employee

    return await resolve_bindable_employee(
        tenant_id=tenant_id, user_id=user_id, employee_id=employee_id,
    )


async def _default_model_probe(tenant_id: str, model_instance_id: str) -> Any:
    from app.dsh_runtime.profile.catalog import MongoModelCatalog

    return await MongoModelCatalog().resolve(tenant_id, model_instance_id)


def parse_request(raw: Any) -> PreferenceDocument:
    """把 API 入参解析成偏好文档。

    结构非法与"工具加法项"都在这里拦下，保证路由层不再各写一遍 422 判定
    （FR-021 要求任何"启用工具"的写入都被拒绝）。
    """
    if not isinstance(raw, Mapping):
        raise PreferenceValidationError("invalid_preferences", "偏好必须是 JSON 对象")
    tools = raw.get("tools")
    if isinstance(tools, Mapping):
        illegal = sorted(str(key) for key in tools if key not in TOOL_SEGMENT_KEYS)
        if illegal:
            raise PreferenceValidationError(
                "tool_enable_forbidden",
                "工具不可作为独立启用项，偏好只支持关闭默认工具",
                details={"fields": illegal},
            )
    try:
        return PreferenceDocument.model_validate(dict(raw))
    except ValidationError as exc:
        raise PreferenceValidationError(
            "invalid_preferences",
            "偏好结构非法",
            details={
                "errors": [
                    {"loc": list(error.get("loc") or ()), "message": str(error.get("msg") or "")}
                    for error in exc.errors()[:5]
                ],
            },
        ) from exc


class PreferenceValidator:
    """偏好写入校验 + 能力目录计算。"""

    def __init__(
        self,
        *,
        plugin_ids_provider: PluginIdsProvider | None = None,
        ontology_ids_provider: OntologyIdsProvider | None = None,
        memory_identity_provider: MemoryIdentityProvider | None = None,
        runtime_mode_probe: RuntimeModeProbe | None = None,
        employee_probe: EmployeeProbe | None = None,
        model_probe: ModelProbe | None = None,
    ) -> None:
        self._plugin_ids_provider = plugin_ids_provider or _default_plugin_ids
        self._ontology_ids_provider = ontology_ids_provider or _default_ontology_ids
        self._memory_identity_provider = memory_identity_provider or _default_memory_identity
        self._runtime_mode_probe = runtime_mode_probe or _default_runtime_mode
        self._employee_probe = employee_probe or _default_employee_probe
        self._model_probe = model_probe or _default_model_probe

    # ── 运行模式 ───────────────────────────────────────────────────────────

    async def runtime_mode(self) -> str:
        """把 065 的按需开关投影成三态；探测失败按非按需处理（fail-closed）。"""
        try:
            mode = str(await self._runtime_mode_probe() or "off").strip().lower()
        except Exception as exc:  # noqa: BLE001 - 探测失败 → 视为 off
            logger.warning("runtime mode probe failed, treat as off: %s", exc)
            return "off"
        return mode if mode in RUNTIME_MODES else "off"

    # ── 目录 ───────────────────────────────────────────────────────────────

    async def allowed_memory_scopes(self, tenant_id: str, user_id: str) -> tuple[str, ...]:
        """个人恒可用；project/department 需要对应身份（FR-010）。"""
        scopes: list[str] = [MEMORY_SCOPE_PERSONAL]
        try:
            context = await self._memory_identity_provider(tenant_id, user_id)
        except Exception as exc:  # noqa: BLE001 - 解析失败只保留 personal
            logger.warning("memory identity resolution failed, personal only: %s", exc)
            return tuple(scopes)
        if getattr(context, "visible_project_keys", frozenset()):
            scopes.append("project")
        if getattr(context, "visible_department_ids", frozenset()):
            scopes.append("department")
        return tuple(scopes)

    async def catalog(
        self,
        tenant_id: str,
        user_id: str,
        *,
        tolerant: bool = True,
    ) -> CapabilityCatalog:
        """``tolerant``（读取路径）把目录异常降级成空集合；写入路径必须抛出。"""
        if tolerant:
            try:
                plugins = await self._plugin_ids(tenant_id, user_id)
            except Exception as exc:  # noqa: BLE001 - 读取路径降级
                logger.warning("plugin catalog unavailable: %s", exc)
                plugins = ()
            ontologies: frozenset[str] = frozenset()
            try:
                ontologies = frozenset(await self._ontology_ids(tenant_id, user_id))
            except Exception as exc:  # noqa: BLE001
                logger.warning("ontology catalog unavailable: %s", exc)
        else:
            try:
                plugins = await self._plugin_ids(tenant_id, user_id)
            except Exception as exc:  # noqa: BLE001 - 目录不可用即不可写（不谎报"不可见"）
                raise PreferenceValidationError(
                    "plugin_catalog_unavailable",
                    "无法确认可用插件集合，拒绝写入",
                ) from exc
            try:
                ontologies = frozenset(await self._ontology_ids(tenant_id, user_id))
            except Exception as exc:  # noqa: BLE001 - 可见性解析失败即不可写（FR-018）
                raise PreferenceValidationError(
                    "ontology_catalog_unavailable",
                    "无法确认本体可见集合，拒绝写入",
                ) from exc
        return CapabilityCatalog(
            plugins=plugins,
            ontologies=ontologies,
            memory_scopes=await self.allowed_memory_scopes(tenant_id, user_id),
            runtime_mode=await self.runtime_mode(),
        )

    async def _plugin_ids(self, tenant_id: str, user_id: str) -> tuple[str, ...]:
        rows = await self._plugin_ids_provider(tenant_id, user_id)
        return tuple(sorted({str(item) for item in rows if str(item)}))

    async def _ontology_ids(self, tenant_id: str, user_id: str) -> tuple[str, ...]:
        rows = await self._ontology_ids_provider(tenant_id, user_id)
        return tuple(sorted({str(item) for item in rows if str(item)}))

    # ── 校验 ───────────────────────────────────────────────────────────────

    async def validate(
        self,
        *,
        tenant_id: str,
        user_id: str,
        document: PreferenceDocument,
    ) -> CapabilityCatalog:
        """整篇校验；任一硬约束不满足即抛 :class:`PreferenceValidationError`。"""
        if not tenant_id or not user_id:
            raise PreferenceValidationError("identity_required", "缺少可信用户身份")
        catalog = await self.catalog(tenant_id, user_id, tolerant=False)
        self._validate_plugins(document, catalog)
        self._validate_memory(document, catalog)
        self._validate_ontology(document, catalog)
        await self._validate_employee(tenant_id, user_id, document)
        await self._validate_model(tenant_id, document)
        return catalog

    def _validate_plugins(self, document: PreferenceDocument, catalog: CapabilityCatalog) -> None:
        available = set(catalog.plugins)
        referenced = list(dict.fromkeys([*document.plugins.enabled, *document.plugins.modes]))
        unknown = [plugin_id for plugin_id in referenced if plugin_id not in available]
        if unknown:
            raise PreferenceValidationError(
                "plugin_unavailable",
                "偏好引用的插件不在当前可见且已启用的插件集合内",
                details={"plugins": unknown},
            )
        deferred = [
            plugin_id
            for plugin_id, mode in document.plugins.modes.items()
            if mode == PLUGIN_MODE_DEFERRED
        ]
        if deferred and catalog.runtime_mode != RUNTIME_MODE_ON_DEMAND:
            raise PreferenceValidationError(
                "plugin_mode_requires_on_demand",
                "当前平台运行模式不是按需加载，插件模式只能为 eager",
                details={"plugins": deferred, "runtimeMode": catalog.runtime_mode},
            )

    def _validate_memory(self, document: PreferenceDocument, catalog: CapabilityCatalog) -> None:
        allowed = set(catalog.memory_scopes)
        rejected = [scope for scope in document.memory.scopes if scope not in allowed]
        if rejected:
            raise PreferenceValidationError(
                "memory_scope_forbidden",
                "用户不具备所选记忆范围所需的身份",
                details={"scopes": rejected, "allowed": sorted(allowed)},
            )

    def _validate_ontology(self, document: PreferenceDocument, catalog: CapabilityCatalog) -> None:
        if document.ontology.scope != ONTOLOGY_SCOPE_SELECTED:
            return
        rejected = [item for item in document.ontology.ids if item not in catalog.ontologies]
        if rejected:
            raise PreferenceValidationError(
                "ontology_not_visible",
                "选定本体不在当前可见授权集合内",
                details={"ontologies": rejected},
            )

    async def _validate_employee(
        self, tenant_id: str, user_id: str, document: PreferenceDocument,
    ) -> None:
        employee_id = document.employee.employee_id
        if not employee_id:
            return
        from app.employees.session_binding import EmployeeBindError

        try:
            await self._employee_probe(tenant_id, user_id, employee_id)
        except (EmployeeBindError, ValueError) as exc:
            raise PreferenceValidationError(
                "employee_unavailable",
                "所选数字员工不可用或无权使用",
                details={"employeeId": employee_id, "reason": str(exc)},
            ) from exc

    async def _validate_model(self, tenant_id: str, document: PreferenceDocument) -> None:
        model_instance_id = document.model.model_instance_id
        if not model_instance_id:
            return
        try:
            await self._model_probe(tenant_id, model_instance_id)
        except ValueError as exc:
            raise PreferenceValidationError(
                "model_unavailable",
                "所选模型不可用或无权访问",
                details={"modelInstanceId": model_instance_id, "reason": str(exc)},
            ) from exc

    # ── 失效标记（FR-004 / FR-028：只标记，不删除，不报错） ────────────────

    async def stale_references(
        self,
        *,
        tenant_id: str,
        user_id: str,
        document: PreferenceDocument,
        catalog: CapabilityCatalog | None = None,
    ) -> dict[str, list[str]]:
        catalog = catalog or await self.catalog(tenant_id, user_id, tolerant=True)
        markers: dict[str, list[str]] = {}

        available_plugins = set(catalog.plugins)
        plugins = [
            plugin_id
            for plugin_id in dict.fromkeys([*document.plugins.enabled, *document.plugins.modes])
            if plugin_id not in available_plugins
        ]
        if plugins:
            markers["plugins"] = plugins

        if document.ontology.scope == ONTOLOGY_SCOPE_SELECTED:
            ontologies = [item for item in document.ontology.ids if item not in catalog.ontologies]
            if ontologies:
                markers["ontology"] = ontologies

        allowed_scopes = set(catalog.memory_scopes)
        memory = [scope for scope in document.memory.scopes if scope not in allowed_scopes]
        if memory:
            markers["memory"] = memory

        employee_id = document.employee.employee_id
        if employee_id:
            from app.employees.session_binding import EmployeeBindError

            try:
                await self._employee_probe(tenant_id, user_id, employee_id)
            except (EmployeeBindError, ValueError):
                markers["employee"] = [employee_id]
            except Exception as exc:  # noqa: BLE001 - 基础设施异常不等于失效
                logger.warning("employee probe failed, assume usable: %s", exc)

        model_instance_id = document.model.model_instance_id
        if model_instance_id:
            try:
                await self._model_probe(tenant_id, model_instance_id)
            except ValueError:
                markers["model"] = [model_instance_id]
            except Exception as exc:  # noqa: BLE001
                logger.warning("model probe failed, assume usable: %s", exc)

        return markers


def document_payload(document: PreferenceDocument) -> dict[str, Any]:
    """规范形序列化（camelCase），供落盘/读回与 API 输出共用。"""
    return dump_preferences(document)


__all__ = [
    "CapabilityCatalog",
    "MEMORY_SCOPE_PERSONAL",
    "PreferenceValidationError",
    "PreferenceValidator",
    "RUNTIME_MODES",
    "RUNTIME_MODE_ON_DEMAND",
    "TOOL_SEGMENT_KEYS",
    "document_payload",
    "parse_request",
]
