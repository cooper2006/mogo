"""会话能力基线端点（066 FR-006 / FR-007 / FR-027 / FR-030）。

三层写入里的"本会话"层：

* ``GET    /api/v1/sessions/{session_id}/capability-baseline`` 读基线 + 失效标记 +
  ``preferenceUpdated``（偏好版本已前进 → 界面提示"我的默认已更新"）；
* ``PUT    /api/v1/sessions/{session_id}/capability-baseline`` 整段覆盖基线（旧基线
  进 ``history`` 供撤回），只动会话，不动偏好、不动员工档案快照；
* ``POST   /api/v1/sessions/{session_id}/capability-baseline/rollback`` 撤回上一次覆盖；
* ``POST   /api/v1/sessions/{session_id}/capability-baseline/from-preferences``
  「用偏好覆盖会话基线」（FR-007 动作一）；
* ``POST   /api/v1/sessions/{session_id}/capability-baseline/promote``
  「用会话基线提升为偏好」（FR-007 动作二，走偏好版本乐观锁）。

身份只取 ``require_end_user_principal``（FR-030）：会话必须属于令牌用户，否则 404。
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.api.principal import ApiPrincipal, require_end_user_principal
from app.capability_preferences.baseline import (
    SessionCapabilityBaselineStore,
    SessionNotFound,
    baseline_document,
    baseline_payload,
)
from app.capability_preferences.document import dump_preferences, parse_document
from app.capability_preferences.store import CapabilityPreferenceStore, PreferenceConflict
from app.capability_preferences.validation import (
    CapabilityCatalog,
    PreferenceValidationError,
    PreferenceValidator,
    parse_request,
)

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_end_user_principal)])

baseline_store = SessionCapabilityBaselineStore()
preference_store = CapabilityPreferenceStore()
validator = PreferenceValidator()


class BaselineUpdatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferences: dict[str, Any] = Field(default_factory=dict)


def _rejected(exc: PreferenceValidationError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.as_detail())


def _conflict(exc: PreferenceConflict) -> HTTPException:
    return HTTPException(
        status_code=409,
        detail={
            "code": "preference_version_conflict",
            "message": "偏好已被其他设备或标签页更新，请刷新后重试",
            "currentVersion": exc.current_version,
        },
    )


async def _validated_catalog(
    principal: ApiPrincipal, preferences: dict[str, Any]
) -> tuple[Any, CapabilityCatalog]:
    """写入路径统一校验：与偏好写入同一套硬约束（FR-015 / FR-018 / FR-023 …）。"""
    document = parse_request(preferences)
    catalog = await validator.validate(
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        document=document,
    )
    return document, catalog


async def _response(
    principal: ApiPrincipal,
    session_id: str,
    *,
    catalog: CapabilityCatalog | None = None,
) -> dict[str, Any]:
    data = await baseline_store.read(
        tenant_id=principal.tenant_id, user_id=principal.user_id, session_id=session_id
    )
    if not data.get("exists"):
        # 读取不写库：缺失基线等价"空偏好基线"，界面按 FR-027 预填即空选择。
        if not data.get("preferences"):
            data["preferences"] = dump_preferences(parse_document(None))
    document = parse_document(data.get("preferences"))
    if catalog is None:
        catalog = await validator.catalog(
            principal.tenant_id, principal.user_id, tolerant=True
        )
    invalid = await validator.stale_references(
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        document=document,
        catalog=catalog,
    )
    return {
        "sessionId": session_id,
        "exists": bool(data.get("exists")),
        "preferences": dump_preferences(document),
        "sourceVersion": int(data.get("source_version") or 0),
        "preferenceVersion": int(data.get("preference_version") or 0),
        # 只在"已有基线"时才算过期：还没物化过基线的会话没有可比对版本。
        "preferenceUpdated": bool(data.get("exists"))
        and int(data.get("source_version") or 0) < int(data.get("preference_version") or 0),
        "updatedAt": str(data.get("updated_at") or ""),
        "canRollback": bool(data.get("history")),
        "invalid": invalid,
        "catalog": catalog.as_dict(),
    }


@router.get("/sessions/{session_id}/capability-baseline")
async def get_capability_baseline(
    session_id: str,
    principal: ApiPrincipal = Depends(require_end_user_principal),
) -> dict[str, Any]:
    return {"code": 0, "data": await _response(principal, session_id)}


@router.put("/sessions/{session_id}/capability-baseline")
async def put_capability_baseline(
    session_id: str,
    payload: BaselineUpdatePayload = Body(...),
    principal: ApiPrincipal = Depends(require_end_user_principal),
) -> dict[str, Any]:
    try:
        document, catalog = await _validated_catalog(principal, payload.preferences)
    except PreferenceValidationError as exc:
        logger.info(
            "capability_baseline_rejected tenant_id=%s user_id=%s session_id=%s code=%s",
            principal.tenant_id, principal.user_id, session_id, exc.code,
        )
        raise _rejected(exc) from exc
    raw = await preference_store.load_raw(principal.tenant_id, principal.user_id)
    try:
        await baseline_store.replace(
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            session_id=session_id,
            document=document,
            source_version=int((raw or {}).get("version") or 0),
        )
    except SessionNotFound as exc:
        raise HTTPException(status_code=404, detail="Session not found") from exc
    logger.info(
        "capability_baseline_replaced tenant_id=%s user_id=%s session_id=%s",
        principal.tenant_id, principal.user_id, session_id,
    )
    return {"code": 0, "data": await _response(principal, session_id, catalog=catalog)}


@router.post("/sessions/{session_id}/capability-baseline/rollback")
async def rollback_capability_baseline(
    session_id: str,
    principal: ApiPrincipal = Depends(require_end_user_principal),
) -> dict[str, Any]:
    try:
        await baseline_store.rollback(
            tenant_id=principal.tenant_id, user_id=principal.user_id, session_id=session_id
        )
    except SessionNotFound as exc:
        raise HTTPException(status_code=404, detail="Session not found") from exc
    return {"code": 0, "data": await _response(principal, session_id)}


@router.post("/sessions/{session_id}/capability-baseline/from-preferences")
async def apply_preferences_to_baseline(
    session_id: str,
    principal: ApiPrincipal = Depends(require_end_user_principal),
) -> dict[str, Any]:
    """「用偏好覆盖会话基线」：显式动作，不做隐式回溯（FR-007）。"""
    raw = await preference_store.load_raw(principal.tenant_id, principal.user_id)
    document = parse_document((raw or {}).get("preferences"))
    try:
        await baseline_store.replace(
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            session_id=session_id,
            document=document,
            source_version=int((raw or {}).get("version") or 0),
        )
    except SessionNotFound as exc:
        raise HTTPException(status_code=404, detail="Session not found") from exc
    logger.info(
        "capability_baseline_from_preferences tenant_id=%s user_id=%s session_id=%s",
        principal.tenant_id, principal.user_id, session_id,
    )
    return {"code": 0, "data": await _response(principal, session_id)}


@router.post("/sessions/{session_id}/capability-baseline/promote")
async def promote_baseline_to_preferences(
    session_id: str,
    principal: ApiPrincipal = Depends(require_end_user_principal),
) -> dict[str, Any]:
    """「用会话基线提升为偏好」：走偏好写入的同一套校验与版本锁（FR-007 动作二）。"""
    data = await baseline_store.read(
        tenant_id=principal.tenant_id, user_id=principal.user_id, session_id=session_id
    )
    if not data.get("exists"):
        raise HTTPException(status_code=404, detail="Capability baseline not found")
    document = parse_document(data.get("preferences"))
    try:
        catalog = await validator.validate(
            tenant_id=principal.tenant_id, user_id=principal.user_id, document=document
        )
    except PreferenceValidationError as exc:
        logger.info(
            "capability_baseline_promote_rejected tenant_id=%s user_id=%s session_id=%s code=%s",
            principal.tenant_id, principal.user_id, session_id, exc.code,
        )
        raise _rejected(exc) from exc
    raw = await preference_store.load_raw(principal.tenant_id, principal.user_id)
    try:
        await preference_store.save(
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            document=document,
            expected_version=int((raw or {}).get("version") or 0),
        )
    except PreferenceConflict as exc:
        raise _conflict(exc) from exc
    saved = await preference_store.load_raw(principal.tenant_id, principal.user_id)
    logger.info(
        "capability_baseline_promoted tenant_id=%s user_id=%s session_id=%s version=%s",
        principal.tenant_id, principal.user_id, session_id, int((saved or {}).get("version") or 0),
    )
    return {
        "code": 0,
        "data": {
            "version": int((saved or {}).get("version") or 0),
            "preferences": dump_preferences(document),
            "catalog": catalog.as_dict(),
        },
    }
