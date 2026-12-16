"""Skill usage monitoring + anomaly drill-down endpoints (016 FR-1 / FR-2).

* **FR-1** — ``GET /api/skills/monitor/usage`` aggregates the real
  invocation counters (``skill_quality_metrics`` daily buckets, fed by the
  016 collector from chat-api's durable event journal) into volume /
  success-rate / error-rate series at day / hour / minute granularity.
* **FR-2** — ``GET /api/skills/monitor/anomaly/{day}`` drills into one
  anomalous day: the contributing buckets plus the individual
  ``skill.selected`` events from the audit journal when available.

Both degrade honestly: no data → ``data_available=False`` /
``events_available=False``, never fabricated counters.
"""

from __future__ import annotations

from app.core.security import constant_time_equals

from datetime import date, datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query
from app.security.service_token import ServiceTokenHeader

from app.core.db import get_db
from app.services.skill_market.skill_monitoring import (
    MonitorError,
    skill_anomaly_drilldown,
    skill_usage_monitor,
)

# 025 T035：prefix 曾误写 "/api/skills/monitor"，叠加 api_router 的 "/api" 前缀后
# 实际路由为 "/api/api/skills/monitor/*"，与前端调用不符。改为 "/skills/monitor"。
router = APIRouter(prefix="/skills/monitor", tags=["skill-monitoring"])


def _require_service(token: str) -> None:
    from app.core.config import settings

    expected = str(settings.backend_service_token or "")
    if not token or not expected or not constant_time_equals(token, expected):
        raise HTTPException(status_code=401, detail="invalid_service_token")


def _tenant_id(payload_key: str, query_tenant_id: str) -> str:
    return str(query_tenant_id or payload_key or "").strip()


@router.get("/usage")
async def monitor_usage(
    tenant_id: str = Query(default=""),
    skill_key: str = Query(default=""),
    days: int = Query(default=7, ge=1, le=366),
    granularity: str = Query(default="day"),
    service_token: ServiceTokenHeader = "",
) -> dict[str, Any]:
    """FR-1: skill usage monitoring (volume / success-rate / error-rate series)."""
    _require_service(service_token)
    if not tenant_id:
        raise HTTPException(status_code=400, detail="tenant_id is required")
    try:
        db = get_db()
        result = await skill_usage_monitor(
            db,
            tenant_id=tenant_id,
            skill_key=skill_key,
            days=days,
            granularity=granularity,
        )
    except MonitorError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "message": "ok", "data": result}


@router.get("/anomaly/{day}")
async def monitor_anomaly_drilldown(
    day: str,
    tenant_id: str = Query(default=""),
    skill_key: str = Query(default=""),
    limit: int = Query(default=100, ge=1, le=500),
    service_token: ServiceTokenHeader = "",
) -> dict[str, Any]:
    """FR-2: drill down one anomalous day (buckets + underlying skill events)."""
    _require_service(service_token)
    if not tenant_id or not skill_key:
        raise HTTPException(status_code=400, detail="tenant_id and skill_key are required")
    try:
        date.fromisoformat(day)
    except ValueError:
        raise HTTPException(status_code=400, detail="day must be ISO format YYYY-MM-DD")
    db = get_db()
    result = await skill_anomaly_drilldown(
        db,
        tenant_id=tenant_id,
        skill_key=skill_key,
        day=day,
        limit=limit,
    )
    return {"code": 0, "message": "ok", "data": result}


__all__ = ["router"]
