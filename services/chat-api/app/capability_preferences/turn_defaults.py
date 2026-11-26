"""turn 级能力回落（066 FR-004 / FR-009 / FR-012 ~ FR-016）。

一轮对话开始时确定"哪些能力按偏好默认执行"：

* 已有会话 → 以**会话基线**为准（FR-006/FR-027 的物化结果）；
* 新建会话 → 以**我的默认**（用户偏好）为准（FR-005 语义）；
* 读取任何一步失败 → 空文档，调用方看到的全部是 ``None``，既有行为不变（FR-033）。

这里只做"取值 + 可用性兜底"，不做授权判定：模型走 `MongoModelCatalog().resolve`
（不可见/已下线 → 抛错 → 回落租户默认模型，FR-016），员工走
`resolve_bindable_employee`（失效 → 跳过并标记，FR-015）。
"""

from __future__ import annotations

import logging
from typing import Any

from .baseline import baseline_document, baseline_payload
from .document import PreferenceDocument, parse_document
from .effective import default_employee_id, default_model_instance_id
from .store import CapabilityPreferenceStore

logger = logging.getLogger(__name__)


async def turn_capability_document(
    *,
    tenant_id: str,
    user_id: str,
    session_row: dict[str, Any] | None = None,
    store: CapabilityPreferenceStore | None = None,
) -> PreferenceDocument:
    """本轮生效的偏好基线文档；任何异常都降级为空偏好（零回归）。"""
    try:
        if session_row is not None and baseline_payload(session_row) is not None:
            return baseline_document(session_row)
        raw = await (store or CapabilityPreferenceStore()).load_raw(tenant_id, user_id)
        return parse_document((raw or {}).get("preferences"))
    except Exception as exc:  # noqa: BLE001 - 偏好读取失败不等于本轮失败
        logger.warning("capability preference turn defaults read failed: %s", exc)
        return parse_document(None)


async def resolve_default_model(
    tenant_id: str,
    document: PreferenceDocument,
    *,
    resolver: Any | None = None,
) -> str | None:
    """偏好默认模型；不可用（下线/无权限/已删）时返回 ``None``（FR-016）。"""
    model_instance_id = default_model_instance_id(document)
    if not model_instance_id or not tenant_id:
        return None
    try:
        if resolver is None:
            from app.dsh_runtime.profile.catalog import MongoModelCatalog

            resolver = MongoModelCatalog().resolve
        await resolver(tenant_id, model_instance_id)
    except Exception as exc:  # noqa: BLE001 - 失效即回落租户默认模型
        logger.info(
            "capability preference default model unavailable: tenant_id=%s model=%s err=%s",
            tenant_id, model_instance_id, exc,
        )
        return None
    return model_instance_id


async def resolve_default_employee(
    tenant_id: str,
    user_id: str,
    document: PreferenceDocument,
    *,
    resolver: Any | None = None,
) -> Any | None:
    """偏好默认员工；不可用时返回 ``None``（FR-015：静默跳过，不改写偏好）。"""
    employee_id = default_employee_id(document)
    if not employee_id or not tenant_id or not user_id:
        return None
    try:
        if resolver is None:
            from app.employees.session_binding import resolve_bindable_employee

            resolver = resolve_bindable_employee
        return await resolver(tenant_id=tenant_id, user_id=user_id, employee_id=employee_id)
    except Exception as exc:  # noqa: BLE001 - 失效员工不阻塞本轮
        logger.info(
            "capability preference default employee unavailable: tenant_id=%s employee=%s err=%s",
            tenant_id, employee_id, exc,
        )
        return None
