"""067 会话内能力选择：本轮临时选择的规范化与收窄口径。

见 ``specs/067-composer-capability-picker/spec.md``。本模块只做**纯规范化**：

* 不访问数据库、不做权限判定——可见性由各生效侧既有判定收敛，避免第二套授权；
* 结果只用于本轮请求，不写回偏好、不写回会话文档（FR-007）。

生效侧约定（FR-012 / FR-016）：

* 插件：``compiler`` 以 plugin catalog 收敛，不可见即不进常驻集合；
* 本体：``/business-index/search`` 与可见本体求交，``all`` 表示不携带过滤（等价现状）；
* 记忆：``enterprise_capabilities.runtime.adapters`` 在 viewer 可见性过滤之后按档位收窄。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Iterable

ONTOLOGY_SCOPE_ALL = "all"
ONTOLOGY_SCOPE_SELECTED = "selected"
ONTOLOGY_SCOPES = (ONTOLOGY_SCOPE_ALL, ONTOLOGY_SCOPE_SELECTED)

MEMORY_SCOPE_PERSONAL = "personal"
MEMORY_SCOPES = (MEMORY_SCOPE_PERSONAL, "project", "department")

# 上限只为防大载荷，不是业务约束：超出部分静默丢弃（FR-009 的"剔除不报错"口径）。
PLUGIN_SELECTION_LIMIT = 50
ONTOLOGY_SELECTION_LIMIT = 100

logger = logging.getLogger(__name__)


def _clean_ids(raw: Any, limit: int) -> tuple[str, ...]:
    """去空、去重、保序、限量；接受 list/tuple/set/None。"""
    if not raw:
        return ()
    if isinstance(raw, str):
        candidates: Iterable[Any] = (raw,)
    elif isinstance(raw, (list, tuple, set, frozenset)):
        candidates = raw
    else:
        return ()
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in candidates:
        value = str(item).strip() if item is not None else ""
        if not value or value in seen:
            continue
        seen.add(value)
        cleaned.append(value)
        if len(cleaned) >= limit:
            break
    return tuple(cleaned)


def normalize_memory_scope(raw: Any) -> str | None:
    """三档之外的取值一律视为"未指定"，沿用现状（不报 4xx，SC-005）。"""
    value = str(raw or "").strip().lower()
    if value and value not in MEMORY_SCOPES:
        # 067 T-003：非法档位静默丢弃，留结构化日志便于排查前端传参错误。
        logger.warning(
            "unsupported memory scope ignored",
            extra={
                "event": "capability_selection.memory_scope_rejected",
                "received": value[:32],
            },
        )
    return value if value in MEMORY_SCOPES else None


def normalize_ontology_scope(raw: Any) -> str:
    value = str(raw or "").strip().lower()
    return value if value in ONTOLOGY_SCOPES else ONTOLOGY_SCOPE_ALL


@dataclass(frozen=True)
class TurnCapabilitySelection:
    """一轮消息上的选择。空字段 = 未声明，行为与未使用选择器时一致（FR-014）。"""

    plugin_ids: tuple[str, ...] = ()
    ontology_scope: str = ONTOLOGY_SCOPE_ALL
    ontology_ids: tuple[str, ...] = ()
    memory_scope: str | None = None

    @property
    def ontology_unrestricted(self) -> bool:
        """``all`` 或"指定了但没勾任何本体"都等价于不限定（spec Q3）。"""
        return self.ontology_scope != ONTOLOGY_SCOPE_SELECTED or not self.ontology_ids

    @property
    def is_empty(self) -> bool:
        return not self.plugin_ids and self.ontology_unrestricted and self.memory_scope is None

    def turn_context(self) -> dict[str, Any]:
        """写进本轮 ``turn_context`` 的最小形态；未声明的键不出现（零回归）。"""
        context: dict[str, Any] = {}
        if self.plugin_ids:
            context["selected_plugin_ids"] = list(self.plugin_ids)
        if not self.ontology_unrestricted:
            context["ontology_scope"] = ONTOLOGY_SCOPE_SELECTED
            context["ontology_ids"] = list(self.ontology_ids)
        if self.memory_scope:
            context["memory_scope"] = self.memory_scope
        return context


def normalize_selection(
    *,
    plugin_ids: Any = None,
    ontology_scope: Any = None,
    ontology_ids: Any = None,
    memory_scope: Any = None,
) -> TurnCapabilitySelection:
    """把请求里的原始值规范化成 ``TurnCapabilitySelection``。"""
    scope = normalize_ontology_scope(ontology_scope)
    return TurnCapabilitySelection(
        plugin_ids=_clean_ids(plugin_ids, PLUGIN_SELECTION_LIMIT),
        ontology_scope=scope,
        # ``all`` 时丢弃 ids，避免"全部"被下游当成分组枚举
        ontology_ids=(
            () if scope == ONTOLOGY_SCOPE_ALL else _clean_ids(ontology_ids, ONTOLOGY_SELECTION_LIMIT)
        ),
        memory_scope=normalize_memory_scope(memory_scope),
    )
