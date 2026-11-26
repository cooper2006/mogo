"""用户能力偏好文档（066 FR-002 / FR-010）。

只描述"用户希望默认带什么"，**不承载任何授权**：所有段在合并阶段都只能
收窄既有可见集合（066 FR-022）。文档按 ``(tenant_id, user_id)`` 唯一，与
:mod:`app.capability_preferences.store` 的版本号一起构成"我的默认"层。
"""

from __future__ import annotations

import logging
import re
from typing import Any, Mapping

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

logger = logging.getLogger(__name__)

#: 插件执行模式（065 定义口径，与 065 FR-010 一致）。
PLUGIN_MODE_EAGER = "eager"
PLUGIN_MODE_DEFERRED = "deferred"
PLUGIN_MODES = (PLUGIN_MODE_EAGER, PLUGIN_MODE_DEFERRED)

#: 本体使用范围两态（066 FR-018）。
ONTOLOGY_SCOPE_ALL = "all"
ONTOLOGY_SCOPE_SELECTED = "selected"
ONTOLOGY_SCOPES = (ONTOLOGY_SCOPE_ALL, ONTOLOGY_SCOPE_SELECTED)

#: 记忆三范围（017）。
MEMORY_SCOPES = ("personal", "project", "department")

_SEGMENT_NAMES = (
    "skills",
    "plugins",
    "knowledge",
    "memory",
    "employee",
    "model",
    "tools",
    "ontology",
)

#: 引用 id 的字符集。故意宽松（后端 id 形态多样），但拒绝空白与超长值。
_ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-.:@]{1,160}$")

#: 单段引用数量上限：防止偏好文档被当成凭据库使用。
_MAX_REFERENCES = 200


def _clean_ids(values: Any, *, field: str) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, (list, tuple)):
        raise ValueError(f"{field}_must_be_list")
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        value = str(raw or "").strip()
        if not value:
            continue
        if not _ID_PATTERN.match(value):
            raise ValueError(f"{field}_id_invalid")
        if value in seen:
            continue
        seen.add(value)
        cleaned.append(value)
    if len(cleaned) > _MAX_REFERENCES:
        raise ValueError(f"{field}_too_many")
    return cleaned


class _Segment(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class SkillsSegment(_Segment):
    """技能段：勾选集合即"我默认要用的技能"（只能收窄 catalog 可见集合）。"""

    enabled: list[str] = Field(default_factory=list)

    @field_validator("enabled")
    @classmethod
    def _validate_enabled(cls, value: Any) -> list[str]:
        return _clean_ids(value, field="skill")


class PluginsSegment(_Segment):
    """插件段：常用集合 + 每个安装 id 的执行模式（066 FR-023）。"""

    enabled: list[str] = Field(default_factory=list)
    modes: dict[str, str] = Field(default_factory=dict)

    @field_validator("enabled")
    @classmethod
    def _validate_enabled(cls, value: Any) -> list[str]:
        return _clean_ids(value, field="plugin")

    @field_validator("modes", mode="before")
    @classmethod
    def _validate_modes(cls, value: Any) -> dict[str, str]:
        if value is None:
            return {}
        if not isinstance(value, Mapping):
            raise ValueError("plugin_modes_must_be_object")
        cleaned: dict[str, str] = {}
        for raw_key, raw_mode in value.items():
            key = str(raw_key or "").strip()
            if not key or not _ID_PATTERN.match(key):
                raise ValueError("plugin_mode_id_invalid")
            mode = str(raw_mode or "").strip().lower()
            if mode not in PLUGIN_MODES:
                raise ValueError("plugin_mode_invalid")
            cleaned[key] = mode
        if len(cleaned) > _MAX_REFERENCES:
            raise ValueError("plugin_modes_too_many")
        return cleaned


class KnowledgeSegment(_Segment):
    """知识库段：默认参与的知识库与知识问答模式（FR-012）。"""

    base_ids: list[str] = Field(default_factory=list, alias="baseIds")
    qa_enabled: bool | None = Field(default=None, alias="qaEnabled")

    @field_validator("base_ids")
    @classmethod
    def _validate_base_ids(cls, value: Any) -> list[str]:
        return _clean_ids(value, field="knowledge_base")


class MemorySegment(_Segment):
    """记忆段：范围与自动沉淀开关（FR-011）。"""

    scopes: list[str] = Field(default_factory=list)
    auto_sediment: bool | None = Field(default=None, alias="autoSediment")

    @field_validator("scopes", mode="before")
    @classmethod
    def _validate_scopes(cls, value: Any) -> list[str]:
        cleaned = _clean_ids(value, field="memory_scope")
        for scope in cleaned:
            if scope not in MEMORY_SCOPES:
                raise ValueError("memory_scope_invalid")
        return cleaned


class EmployeeSegment(_Segment):
    """默认数字员工（FR-014）。"""

    employee_id: str | None = Field(default=None, alias="employeeId")

    @field_validator("employee_id")
    @classmethod
    def _validate_employee_id(cls, value: Any) -> str | None:
        text = str(value or "").strip()
        if not text:
            return None
        if not _ID_PATTERN.match(text):
            raise ValueError("employee_id_invalid")
        return text


class ModelSegment(_Segment):
    """默认模型（FR-013）。"""

    model_instance_id: str | None = Field(default=None, alias="modelInstanceId")

    @field_validator("model_instance_id")
    @classmethod
    def _validate_model_id(cls, value: Any) -> str | None:
        text = str(value or "").strip()
        if not text:
            return None
        if not _ID_PATTERN.match(text):
            raise ValueError("model_instance_id_invalid")
        return text


class ToolsSegment(_Segment):
    """工具减法项：只有"关闭"语义（FR-021）。"""

    disabled: list[str] = Field(default_factory=list)

    @field_validator("disabled")
    @classmethod
    def _validate_disabled(cls, value: Any) -> list[str]:
        return _clean_ids(value, field="tool")


class OntologySegment(_Segment):
    """本体使用范围：全部可见 / 选定子集，两态互斥（FR-018）。"""

    scope: str = ONTOLOGY_SCOPE_ALL
    ids: list[str] = Field(default_factory=list)

    @field_validator("scope")
    @classmethod
    def _validate_scope(cls, value: Any) -> str:
        text = str(value or ONTOLOGY_SCOPE_ALL).strip().lower()
        if text not in ONTOLOGY_SCOPES:
            raise ValueError("ontology_scope_invalid")
        return text

    @field_validator("ids")
    @classmethod
    def _validate_ids(cls, value: Any) -> list[str]:
        return _clean_ids(value, field="ontology")

    @model_validator(mode="after")
    def _validate_two_states(self) -> "OntologySegment":
        if self.scope == ONTOLOGY_SCOPE_ALL and self.ids:
            raise ValueError("ontology_scope_conflict")
        return self


_SEGMENT_MODELS: dict[str, type[_Segment]] = {
    "skills": SkillsSegment,
    "plugins": PluginsSegment,
    "knowledge": KnowledgeSegment,
    "memory": MemorySegment,
    "employee": EmployeeSegment,
    "model": ModelSegment,
    "tools": ToolsSegment,
    "ontology": OntologySegment,
}


class PreferenceDocument(_Segment):
    """八段偏好文档（066 FR-002）。缺省段等于"该段未设置"，不是"全关"。"""

    skills: SkillsSegment = Field(default_factory=SkillsSegment)
    plugins: PluginsSegment = Field(default_factory=PluginsSegment)
    knowledge: KnowledgeSegment = Field(default_factory=KnowledgeSegment)
    memory: MemorySegment = Field(default_factory=MemorySegment)
    employee: EmployeeSegment = Field(default_factory=EmployeeSegment)
    model: ModelSegment = Field(default_factory=ModelSegment)
    tools: ToolsSegment = Field(default_factory=ToolsSegment)
    ontology: OntologySegment = Field(default_factory=OntologySegment)


def empty_document() -> PreferenceDocument:
    return PreferenceDocument()


def parse_document(raw: Any) -> PreferenceDocument:
    """容错解析已落盘的偏好（Edge Case「偏好数据损坏」）。

    任一段解析失败只丢弃该段并记一条 warning，绝不抛错——偏好是**收窄**层，
    坏数据退化为"该段未设置"比 500 更安全。
    """
    if isinstance(raw, PreferenceDocument):
        return raw
    if not isinstance(raw, Mapping):
        return empty_document()
    segments: dict[str, _Segment] = {}
    for name in _SEGMENT_NAMES:
        value = raw.get(name)
        if value is None:
            continue
        model = _SEGMENT_MODELS[name]
        try:
            segments[name] = model.model_validate(value)
        except Exception as exc:  # noqa: BLE001 - 坏段降级为未设置
            logger.warning("capability preference segment dropped: %s (%s)", name, exc)
    try:
        return PreferenceDocument.model_validate(segments)
    except Exception as exc:  # noqa: BLE001
        logger.warning("capability preference document dropped: %s", exc)
        return empty_document()


def dump_preferences(document: PreferenceDocument) -> dict[str, Any]:
    """规范形（camelCase 别名）序列化，供落盘与 API 输出。"""
    return document.model_dump(by_alias=True)


def is_empty(document: PreferenceDocument) -> bool:
    """整篇等价空偏好（零回归闸门，066 FR-033）。"""
    return document.model_dump(by_alias=True) == empty_document().model_dump(by_alias=True)
