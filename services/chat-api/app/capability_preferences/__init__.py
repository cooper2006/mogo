"""用户能力偏好（066）：跨会话的"我的默认"层。

模块划分：

* :mod:`.document` —— 八段偏好文档的 schema 与容错解析；
* :mod:`.store` —— 持久化与版本乐观锁；
* :mod:`.validation` —— 能力目录计算与写入校验（422）；
* :mod:`.placement` —— 偏好插件模式 → 运行时放置（与 065 对接）。
"""

from __future__ import annotations

from .document import (
    MEMORY_SCOPES,
    ONTOLOGY_SCOPES,
    ONTOLOGY_SCOPE_ALL,
    ONTOLOGY_SCOPE_SELECTED,
    PLUGIN_MODES,
    PLUGIN_MODE_DEFERRED,
    PLUGIN_MODE_EAGER,
    PreferenceDocument,
    dump_preferences,
    empty_document,
    is_empty,
    parse_document,
)
from .placement import plugin_placement, plugin_placement_preference
from .store import COLLECTION, CapabilityPreferenceStore, PreferenceConflict
from .validation import (
    CapabilityCatalog,
    PreferenceValidationError,
    PreferenceValidator,
    parse_request,
)

__all__ = [
    "COLLECTION",
    "CapabilityCatalog",
    "CapabilityPreferenceStore",
    "MEMORY_SCOPES",
    "ONTOLOGY_SCOPES",
    "ONTOLOGY_SCOPE_ALL",
    "ONTOLOGY_SCOPE_SELECTED",
    "PLUGIN_MODES",
    "PLUGIN_MODE_DEFERRED",
    "PLUGIN_MODE_EAGER",
    "PreferenceConflict",
    "PreferenceDocument",
    "PreferenceValidationError",
    "PreferenceValidator",
    "dump_preferences",
    "empty_document",
    "is_empty",
    "parse_document",
    "parse_request",
    "plugin_placement",
    "plugin_placement_preference",
]
