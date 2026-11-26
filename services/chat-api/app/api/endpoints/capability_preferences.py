"""用户能力偏好端点（066 FR-001 / FR-003 / FR-004 / FR-030）。

只服务"我的默认"层：身份完全来自令牌（``require_end_user_principal``），不接受
任何外部自报的租户/用户；用户只能读写自己的偏好。

路由：

* ``GET  /api/v1/me/capability-preferences`` —— 读偏好 + 能力目录 + 失效标记；
* ``PUT  /api/v1/me/capability-preferences`` —— 整篇替换 + 版本乐观锁。

错误口径：结构非法/越权 → 422（``detail.code`` 可判），版本冲突 → 409 并回带
``currentVersion``，读取路径永不 500。
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.api.principal import ApiPrincipal, require_end_user_principal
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
store = CapabilityPreferenceStore()
validator = PreferenceValidator()


class PreferenceUpdatePayload(BaseModel):
    """整篇替换入参：``version`` 为乐观锁期望值（首次写入为 0）。"""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(default=0, ge=0)
    preferences: dict[str, Any] = Field(default_factory=dict)


def _conflict(exc: PreferenceConflict) -> HTTPException:
    return HTTPException(
        status_code=409,
        detail={
            "code": "preference_version_conflict",
            "message": "偏好已被其他设备或标签页更新，请刷新后重试",
            "currentVersion": exc.current_version,
        },
    )


def _rejected(exc: PreferenceValidationError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.as_detail())


async def _snapshot(
    principal: ApiPrincipal,
    *,
    version: int,
    preferences: dict[str, Any],
    catalog: CapabilityCatalog,
) -> dict[str, Any]:
    document = parse_document(preferences)
    return {
        "version": int(version),
        "preferences": preferences,
        "invalid": await validator.stale_references(
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            document=document,
            catalog=catalog,
        ),
        "catalog": catalog.as_dict(),
        "runtimeMode": catalog.runtime_mode,
    }


@router.get("/me/capability-preferences")
async def get_capability_preferences(
    principal: ApiPrincipal = Depends(require_end_user_principal),
) -> dict[str, Any]:
    raw = await store.load_raw(principal.tenant_id, principal.user_id)
    version = int((raw or {}).get("version") or 0)
    preferences = dump_preferences(await store.load(principal.tenant_id, principal.user_id))
    catalog = await validator.catalog(principal.tenant_id, principal.user_id, tolerant=True)
    return {
        "code": 0,
        "data": await _snapshot(
            principal, version=version, preferences=preferences, catalog=catalog,
        ),
    }


@router.put("/me/capability-preferences")
async def put_capability_preferences(
    payload: PreferenceUpdatePayload = Body(...),
    principal: ApiPrincipal = Depends(require_end_user_principal),
) -> dict[str, Any]:
    try:
        document = parse_request(payload.preferences)
        catalog = await validator.validate(
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            document=document,
        )
        saved = await store.save(
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            document=document,
            expected_version=payload.version,
        )
    except PreferenceValidationError as exc:
        logger.info(
            "capability_preferences_rejected tenant_id=%s user_id=%s code=%s",
            principal.tenant_id, principal.user_id, exc.code,
        )
        raise _rejected(exc) from exc
    except PreferenceConflict as exc:
        raise _conflict(exc) from exc

    raw = await store.load_raw(principal.tenant_id, principal.user_id)
    version = int((raw or {}).get("version") or 0)
    logger.info(
        "capability_preferences_saved tenant_id=%s user_id=%s version=%s",
        principal.tenant_id, principal.user_id, version,
    )
    return {
        "code": 0,
        "data": await _snapshot(
            principal,
            version=version,
            preferences=dump_preferences(saved),
            catalog=catalog,
        ),
    }
