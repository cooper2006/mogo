"""偏好 → 生效值（066 FR-009 / FR-019 / FR-021 / FR-012~FR-016）。

本模块只做**纯函数换算**：偏好文档进去，可以为 ``None`` 的"覆盖值"出来。
``None`` 一律表示"偏好没有表达意见"，调用方必须保持既有行为（零回归，
FR-033）；非 ``None`` 才覆盖默认值。

三条纪律：

* 只能收窄：本体子集与可见授权求交、工具只做减法、知识库不与既有集合扩面；
* 读取永不抛错：异步读取器把后端异常降级为 ``None``；
* 不做授权判定：可见性仍由各能力自身的权威来源计算（FR-011 / FR-022）。
"""

from __future__ import annotations

import logging
from typing import Any

from .document import (
    ONTOLOGY_SCOPE_SELECTED,
    PreferenceDocument,
)
from .store import CapabilityPreferenceStore

logger = logging.getLogger(__name__)


def default_model_instance_id(document: PreferenceDocument) -> str | None:
    """默认模型（FR-016）；未设置返回 ``None``。"""
    return document.model.model_instance_id or None


def default_employee_id(document: PreferenceDocument) -> str | None:
    """默认数字员工（FR-014）；未设置返回 ``None``。"""
    return document.employee.employee_id or None


def knowledge_defaults(document: PreferenceDocument) -> dict[str, Any]:
    """知识库默认范围与问答模式（FR-012）。

    返回 ``{"base_ids": tuple, "qa_enabled": bool|None}``；``qa_enabled`` 为 ``None``
    表示偏好未表态，调用方保留请求原值。
    """
    return {
        "base_ids": tuple(document.knowledge.base_ids),
        "qa_enabled": document.knowledge.qa_enabled,
    }


def memory_scopes(document: PreferenceDocument) -> tuple[str, ...] | None:
    """记忆检索默认范围（FR-010）；未设置返回 ``None``。"""
    scopes = tuple(document.memory.scopes)
    return scopes or None


def auto_sediment(document: PreferenceDocument) -> bool | None:
    """会话结束自动沉淀开关（FR-013）；未设置返回 ``None``（保持现状）。"""
    return document.memory.auto_sediment


def disabled_tool_ids(document: PreferenceDocument) -> tuple[str, ...] | None:
    """工具减法项（FR-021）；无减法返回 ``None``，调用方不做任何过滤。"""
    disabled = tuple(document.tools.disabled)
    return disabled or None


def effective_ontology_ids(
    document: PreferenceDocument,
    visible_ontology_ids: frozenset[str] | set[str] | tuple[str, ...] | None,
) -> frozenset[str] | None:
    """本体生效集合（FR-019 / FR-020）。

    * 未选择子集（两态中的"全部可见"）→ ``None``：维持现状，不启用强制过滤；
    * 选定子集 → 与当前可见授权求交（授权撤销自动收缩、恢复自动恢复）；
    * 可见集合不可解析（``None``）→ ``None``：交给调用方自己的 fail-closed 口径。

    选择记录本身不在这里删除（FR-019）。
    """
    if document.ontology.scope != ONTOLOGY_SCOPE_SELECTED or not document.ontology.ids:
        return None
    if visible_ontology_ids is None:
        return None
    visible = {str(item) for item in visible_ontology_ids if str(item)}
    return frozenset(item for item in document.ontology.ids if item in visible)


async def disabled_tools(
    tenant_id: str,
    user_id: str,
    *,
    store: CapabilityPreferenceStore | None = None,
) -> tuple[str, ...] | None:
    """读取偏好并给出工具减法集合；任何异常降级为 ``None``（零回归）。"""
    if not tenant_id or not user_id:
        return None
    try:
        document = await (store or CapabilityPreferenceStore()).load(tenant_id, user_id)
        return disabled_tool_ids(document)
    except Exception as exc:  # noqa: BLE001 - 读偏好失败不等于能力失效
        logger.warning("capability preference tool subtraction read failed: %s", exc)
        return None


async def ontology_filter(
    tenant_id: str,
    user_id: str,
    *,
    store: CapabilityPreferenceStore | None = None,
    visible_provider: Any | None = None,
) -> frozenset[str] | None:
    """读取偏好并给出本体生效集合；未选择子集时不触发可见性查询（省一次判定）。"""
    if not tenant_id or not user_id:
        return None
    try:
        document = await (store or CapabilityPreferenceStore()).load(tenant_id, user_id)
        if document.ontology.scope != ONTOLOGY_SCOPE_SELECTED or not document.ontology.ids:
            return None
        if visible_provider is None:
            from app.services.ontology_permission import visible_ontology_ids

            visible_provider = visible_ontology_ids
        visible = await visible_provider(tenant_id, user_id)
        return effective_ontology_ids(document, visible)
    except Exception as exc:  # noqa: BLE001 - 读偏好失败保持现状
        logger.warning("capability preference ontology filter read failed: %s", exc)
        return None
