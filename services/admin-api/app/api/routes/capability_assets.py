"""Capability asset registry endpoints (feature 018).

Production wiring with MongoDB persistence (FR-10): capabilities are stored
in the ``capability_assets`` collection so they survive process restarts
and are shareable across replicas.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from app.api.deps import get_current_admin_user
from app.core.db import get_db
from app.security.service_token import ServiceTokenHeader

from app.services.capability_assets.registry import (
    ASSET_STATES,
    COLLECTION,
    AssetError,
    CapabilityAsset,
    PersistedCapabilityRegistry,
)

router = APIRouter(prefix="/api/capabilities", tags=["capability-assets"])

# Module-level singleton registry backed by MongoDB (FR-10).
_registry = PersistedCapabilityRegistry()

# Role names allowed to take a capability asset offline. ``get_current_admin_user``
# resolves ``role_name`` (never ``role``) and rejects the platform tenant, so the
# platform-level names are listed only for parity with the shared role-name sets
# used by trust_ratings / memories / portal_admin. 2026-12-11: a tenant
# administrator is the highest administrator inside a tenant, same as
# ``full_access_admin``.
_OFFLINE_ALLOWED_ROLE_NAMES = frozenset(
    {"平台管理员", "平台超级管理员", "超级管理员", "full_access_admin", "租户管理员"}
)


def _get_registry() -> PersistedCapabilityRegistry:
    return _registry


logger = logging.getLogger(__name__)


async def _audit_write(db: Any, payload: dict[str, Any]) -> None:
    """Best-effort audit write for capability changes.

    A failed audit insert must not fail the caller, but it must be visible in
    the logs: a silent gap here hides who registered or changed a capability.
    """
    from app.core.ids import generate_hex32_id
    from app.position_roles.constants import AUDIT_COLLECTION

    try:
        await db[AUDIT_COLLECTION].insert_one({"_id": generate_hex32_id(), **payload})
    except Exception as exc:  # noqa: BLE001 - audit sink is a soft dependency
        logger.warning("capability audit write failed: %s", exc)


@router.post("/discover")
async def discover_capabilities(
    payload: dict[str, Any],
    service_token: ServiceTokenHeader = "",
) -> dict[str, Any]:
    """Discover capabilities from candidate definitions and register them (FR-2 / FR-10)."""
    from app.core.config import settings

    expected = str(settings.backend_service_token or "")
    if not service_token or not expected or not __import__("hmac").compare_digest(service_token, expected):
        raise HTTPException(status_code=401, detail="invalid_service_token")

    candidates = list(payload.get("candidates") or [])
    discover_tenant = str(payload.get("tenant_id") or payload.get("tenantId") or "") or None
    report = await _get_registry().discover_and_register(candidates, tenant_id=discover_tenant)
    return {
        "code": 0,
        "message": "discovered",
        "data": {
            "discovered": [a.as_dict() for a in report.discovered],
            "needs_manual": report.needs_manual,
            "total_discovered": len(report.discovered),
            "total_needs_manual": len(report.needs_manual),
        },
    }


@router.get("")
async def list_capabilities(
    state: Optional[str] = None,
    service_token: ServiceTokenHeader = "",
) -> dict[str, Any]:
    """List registered capabilities, optionally filtered by state (FR-1)."""
    from app.core.config import settings

    expected = str(settings.backend_service_token or "")
    if not service_token or not expected or not __import__("hmac").compare_digest(service_token, expected):
        raise HTTPException(status_code=401, detail="invalid_service_token")

    if state is not None and state not in ASSET_STATES:
        raise HTTPException(status_code=400, detail=f"invalid state: {state!r}")

    assets = await _get_registry().list_all(state=state)
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "capabilities": [a.as_dict() for a in assets],
            "total": len(assets),
        },
    }


@router.get("/{asset_id}")
async def get_capability(
    asset_id: str,
    service_token: ServiceTokenHeader = "",
) -> dict[str, Any]:
    """Get a single capability asset (FR-1)."""
    from app.core.config import settings

    expected = str(settings.backend_service_token or "")
    if not service_token or not expected or not __import__("hmac").compare_digest(service_token, expected):
        raise HTTPException(status_code=401, detail="invalid_service_token")

    asset = await _get_registry().get(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="capability_not_found")
    return {
        "code": 0,
        "message": "ok",
        "data": asset.as_dict(),
    }


# --- Change endpoints (018 FR-5 / FR-6 / FR-11 / FR-12) -------------------


def _require_service(service_token: str) -> None:
    from app.core.config import settings
    expected = str(settings.backend_service_token or "")
    if not service_token or not expected or not __import__("hmac").compare_digest(service_token, expected):
        raise HTTPException(status_code=401, detail="invalid_service_token")


@router.post("/{asset_id}/contract")
async def update_asset_contract(
    asset_id: str,
    payload: dict[str, Any],
    service_token: ServiceTokenHeader = "",
) -> dict[str, Any]:
    """Replace the asset contract, bumping the version (FR-5, audited FR-11)."""
    _require_service(service_token)
    try:
        diff = await _get_registry().update_contract(asset_id, payload)
    except AssetError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    await _get_registry().audit(asset_id, "contract.updated", {"diff": diff})
    return {"code": 0, "message": "updated", "data": {"diff": diff}}


@router.post("/{asset_id}/state")
async def set_asset_state(
    asset_id: str,
    payload: dict[str, Any],
    service_token: ServiceTokenHeader = "",
) -> dict[str, Any]:
    """Change the asset state; ``offline`` requires an authorized approver (FR-6)."""
    _require_service(service_token)
    state = str(payload.get("state") or "")
    role = str(payload.get("role") or "")
    try:
        await _get_registry().set_state(asset_id, state, role=role)
    except AssetError as exc:
        detail = str(exc)
        status_code = 404 if "not found" in detail else 400
        raise HTTPException(status_code=status_code, detail=detail)
    await _get_registry().audit(asset_id, "state.changed", {"state": state, "role": role})
    return {"code": 0, "message": "state_changed", "data": {"state": state}}


@router.post("/{asset_id}/owner")
async def transfer_asset_owner(
    asset_id: str,
    payload: dict[str, Any],
    service_token: ServiceTokenHeader = "",
) -> dict[str, Any]:
    """Transfer the asset owner role (FR-11; audited inside transfer_owner)."""
    _require_service(service_token)
    role = str(payload.get("role") or "")
    try:
        await _get_registry().transfer_owner(asset_id, role)
    except AssetError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "message": "owner_transferred", "data": {"owner_role": role}}


@router.post("/{asset_id}/a2a-exposed")
async def set_asset_a2a_exposed(
    asset_id: str,
    payload: dict[str, Any],
    service_token: ServiceTokenHeader = "",
) -> dict[str, Any]:
    """Explicitly mark/unmark A2A exposure (FR-12; gates 012 AgentCard)."""
    _require_service(service_token)
    exposed = bool(payload.get("a2a_exposed"))
    try:
        asset = await _get_registry().set_a2a_exposed(asset_id, exposed)
    except AssetError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"code": 0, "message": "ok", "data": asset.as_dict()}


# --- 045 资产中心：admin 只读列表接口（FR-1）--------------------------------
# 区别既有 service-token 端点：用 admin JWT 鉴权，返回 capability_assets
# 集合文档，支持 kind / state 过滤。复用 018 集合，不新增写路径。
admin_router = APIRouter(prefix="/capabilities", tags=["capability-assets-admin"])


@admin_router.get("/list")
async def list_capabilities_admin(
    kind: Optional[str] = None,
    state: Optional[str] = None,
    current_user: dict[str, Any] = Depends(get_current_admin_user),
) -> dict[str, Any]:
    """Admin 只读能力资产列表（045 FR-1）。

    * 鉴权：admin JWT（``get_current_admin_user``），不依赖 ``backend_service_token``；
    * 数据：直接读 018 ``capability_assets`` 集合，返回完整文档（含 ``kind`` /
      ``last_seen_at`` / ``updated_at``），支持 ``kind`` / ``state`` 过滤；
    * 045 P3（D8 租户化）：按当前用户租户过滤；历史无 ``tenant_id`` 的行
      仅 ``default`` 租户可见（employees repository `_scope` 同口径）。
    """
    db = get_db()
    tenant_id = str(current_user.get("tenant_id") or "default")
    if tenant_id == "default":
        tenant_scope: dict[str, Any] = {
            "$or": [
                {"tenant_id": "default"},
                {"tenant_id": {"$exists": False}},
                {"tenant_id": None},
                {"tenant_id": ""},
            ]
        }
    else:
        tenant_scope = {"tenant_id": tenant_id}
    query: dict[str, Any] = {**tenant_scope}
    if kind:
        query["kind"] = kind
    if state:
        query["state"] = state
    projection = {
        "_id": 0,
        "asset_id": 1,
        "name": 1,
        "kind": 1,
        "state": 1,
        "contract": 1,
        "version": 1,
        "owner_role": 1,
        "endpoint": 1,
        "method": 1,
        "a2a_exposed": 1,
        "last_seen_at": 1,
        "updated_at": 1,
    }
    rows = await db[COLLECTION].find(query, projection).sort("asset_id", 1).to_list(
        length=None
    )
    return {"code": 0, "message": "ok", "data": {"items": rows, "total": len(rows)}}


@admin_router.get("/list/employee")
async def list_employee_assets_admin(
    state: Optional[str] = None,
    current_user: dict[str, Any] = Depends(get_current_admin_user),
) -> dict[str, Any]:
    """045 资产中心：数字员工资产列表（051 决策 #2，asset_type=employee）。

    与 ``GET /capabilities/list`` 同口径返回 ``(asset_type=employee, asset_key=employees._id)``
    坐标行，供资产中心前端按统一坐标 join（四徽标语义沿用：评级 / 上架 / 申领 / 在用）。
    """
    from app.employees.repository import EmployeeRepository

    db = get_db()
    tenant_id = str(current_user.get("tenant_id") or "default")
    query: dict[str, Any] = {"tenant_id": tenant_id}
    if state:
        query["status"] = state
    rows = await db["employees"].find(query).sort("created_at", 1).to_list(length=1000)
    items = []
    for row in rows:
        items.append({
            "asset_type": "employee",
            "asset_key": str(row.get("_id") or ""),
            "name": str(row.get("name") or ""),
            "state": str(row.get("status") or "active"),
            "kind": "employee",
            "owner_role": str(row.get("creator_id") or ""),
            "owner": str(row.get("creator_id") or ""),
            "created_by": str(row.get("created_by") or row.get("creator_id") or ""),
            "updated_at": row.get("updated_at"),
            "deleted_at": row.get("deleted_at"),
        })
    return {"code": 0, "message": "ok", "data": {"items": items, "total": len(items)}}


@admin_router.get("/list/dag_definition")
async def list_dag_assets_admin(
    state: Optional[str] = None,
    current_user: dict[str, Any] = Depends(get_current_admin_user),
) -> dict[str, Any]:
    """045 资产中心：编排资产列表（asset_type=dag_definition）。

    编排 = SOP 模板克隆副本等落 ``dag_definitions`` 集合的资产（045 P3），
    ``orchestration_id`` 为 asset_key。active 判定 ``status == published``，
    与 admin-api ``portal_admin._is_active_asset`` / chat-api
    ``listings.is_active_asset`` 同口径。名称回落编排 ID（编排文档无独立
    name 字段，与 chat-api ``_project_asset`` 的回落行为一致）。
    """
    db = get_db()
    tenant_id = str(current_user.get("tenant_id") or "default")
    query: dict[str, Any] = {"tenant_id": tenant_id}
    if state:
        query["status"] = state
    rows = await db["dag_definitions"].find(query).sort("created_at", 1).to_list(length=1000)
    items = []
    for row in rows:
        orchestration_id = str(row.get("orchestration_id") or "")
        items.append({
            "asset_type": "dag_definition",
            "asset_key": orchestration_id,
            "name": str(row.get("name") or "") or orchestration_id,
            "state": str(row.get("status") or ""),
            "kind": "dag_definition",
            "owner_role": str(row.get("owner_role") or ""),
            "owner": str(row.get("user_id") or ""),
            "created_by": str(row.get("user_id") or ""),
            "updated_at": row.get("updated_at"),
            "deleted_at": None,
        })
    return {"code": 0, "message": "ok", "data": {"items": items, "total": len(items)}}


# --- Admin 写接口：注册 / 编辑能力资产（US2 / FR-3 / FR-5 / FR-6）------------


@admin_router.post("/register")
async def register_capability(
    payload: dict[str, Any],
    current_user: dict[str, Any] = Depends(get_current_admin_user),
) -> dict[str, Any]:
    """Admin-writable capability asset registration (US2 / FR-3)."""
    from app.core.db import get_db
    from app.core.ids import generate_hex32_id
    from datetime import datetime, timezone
    from app.services.capability_assets.contract import normalize_contract

    endpoint = str(payload.get("endpoint") or "").strip()
    method = str(payload.get("method") or "POST").upper().strip()
    kind = str(payload.get("kind") or "rest").lower().strip()
    name = str(payload.get("name") or endpoint or "capability").strip()
    tenant_id = str(current_user.get("tenant_id") or "default")
    actor = str(current_user.get("user_id") or "admin")

    if not endpoint:
        raise HTTPException(status_code=400, detail="endpoint required")
    if kind not in {"rest", "mcp", "tool", "connector"}:
        raise HTTPException(status_code=400, detail=f"invalid kind: {kind!r}")

    asset_id = str(payload.get("asset_id") or generate_hex32_id())
    contract_doc = payload.get("contract", {})
    normalized_contract = normalize_contract(contract_doc)

    asset = CapabilityAsset(
        asset_id=asset_id,
        name=name,
        endpoint=endpoint,
        method=str(method),
        kind=kind,
        state=str(payload.get("state") or "active"),
        owner_role=str(payload.get("owner_role") or ""),
        a2a_exposed=bool(payload.get("a2a_exposed") or False),
        contract=normalized_contract,
    )

    db = get_db()
    row = {
        "asset_id": asset.asset_id,
        "key": asset.asset_id,
        "display_name": asset.name,
        "name": asset.name,
        "endpoint": asset.endpoint,
        "method": asset.method,
        "kind": asset.kind,
        "version": str(asset.version),
        "state": asset.state,
        "status": asset.state,
        "owner_role": asset.owner_role,
        "owner": asset.owner_role,
        "a2a_exposed": bool(asset.a2a_exposed),
        "contract": asset.contract.as_dict(),
        "versions": list(asset.versions),
        "updated_at": datetime.now(timezone.utc),
        "tenant_id": tenant_id,
    }
    await db[COLLECTION].replace_one(
        {"asset_id": asset.asset_id, "tenant_id": tenant_id}, row, upsert=True
    )

    # audit log
    await _audit_write(db, {
        "tenant_id": tenant_id,
        "actor": actor,
        "action": "capability.register",
        "target_type": "capability_asset",
        "target_id": asset.asset_id,
        "details": {"name": name, "kind": kind, "endpoint": endpoint, "method": method},
        "created_at": datetime.now(timezone.utc),
    })

    return {"code": 0, "message": "registered", "data": asset.as_dict()}


@admin_router.patch("/{asset_id}")
async def edit_capability(
    asset_id: str,
    payload: dict[str, Any],
    current_user: dict[str, Any] = Depends(get_current_admin_user),
) -> dict[str, Any]:
    """Edit an existing capability asset (FR-5 / FR-6)."""
    from datetime import datetime, timezone
    from app.services.capability_assets.contract import normalize_contract

    db = get_db()
    tenant_id = str(current_user.get("tenant_id") or "default")
    actor = str(current_user.get("user_id") or "admin")

    query = {"asset_id": asset_id, "tenant_id": tenant_id}
    row = await db[COLLECTION].find_one(query)
    if row is None:
        raise HTTPException(status_code=404, detail="capability_not_found")

    # rebuild CapabilityAsset from DB row
    old_contract_raw = row.get("contract", {})
    old_contract = normalize_contract(old_contract_raw) if old_contract_raw else None

    asset = CapabilityAsset(
        asset_id=str(row.get("asset_id") or ""),
        name=str(row.get("name") or row.get("display_name") or ""),
        contract=old_contract or normalize_contract(None),
        version=int(row.get("version") or 1),
        owner_role=str(row.get("owner_role") or ""),
        state=str(row.get("state") or "active"),
        endpoint=str(row.get("endpoint") or ""),
        method=str(row.get("method") or ""),
        kind=str(row.get("kind") or "rest"),
        a2a_exposed=bool(row.get("a2a_exposed") or False),
        versions=list(row.get("versions") or []),
    )

    changes: dict[str, Any] = {}

    if "name" in payload:
        old_val = asset.name
        asset.name = str(payload["name"]).strip() or old_val
        changes["name"] = {"before": old_val, "after": asset.name}

    if "kind" in payload:
        k = str(payload["kind"]).lower().strip()
        if k not in {"rest", "mcp", "tool", "connector"}:
            raise HTTPException(status_code=400, detail=f"invalid kind: {k!r}")
        asset.kind = k
        changes["kind"] = k

    if "endpoint" in payload:
        asset.endpoint = str(payload["endpoint"]).strip()
        changes["endpoint"] = asset.endpoint

    if "method" in payload:
        asset.method = str(payload["method"]).upper().strip() or "POST"
        changes["method"] = asset.method

    if "owner_role" in payload:
        asset.owner_role = str(payload["owner_role"]).strip()
        changes["owner_role"] = asset.owner_role

    if "state" in payload:
        new_state = str(payload["state"]).lower().strip()
        if new_state not in ASSET_STATES:
            raise HTTPException(status_code=400, detail=f"invalid state: {new_state!r}")
        if (
            new_state == "offline"
            and str(current_user.get("role_name") or "") not in _OFFLINE_ALLOWED_ROLE_NAMES
        ):
            raise HTTPException(status_code=403, detail="offline requires tenant administrator role")
        asset.state = new_state
        changes["state"] = new_state

    if "a2a_exposed" in payload:
        asset.a2a_exposed = bool(payload["a2a_exposed"])
        changes["a2a_exposed"] = asset.a2a_exposed

    if "contract" in payload:
        c = payload["contract"]
        old_c = asset.contract.as_dict()
        new_c = normalize_contract(c).as_dict()
        asset.contract = normalize_contract(c)
        if old_c != new_c:
            asset.update_contract({"input": new_c.get("input",{}), "output": new_c.get("output",{}), "errors": new_c.get("errors",{}), "sla": new_c.get("sla",{})})
        changes["contract"] = True

    if changes:
        await db[COLLECTION].replace_one(query, {
            **{k: v for k, v in _asset_to_row(asset, tenant_id=tenant_id).items()},
        })

    # audit
    await _audit_write(db, {
        "tenant_id": tenant_id,
        "actor": actor,
        "action": "capability.edit",
        "target_type": "capability_asset",
        "target_id": asset.asset_id,
        "details": changes,
        "created_at": datetime.now(timezone.utc),
    })

    return {"code": 0, "message": "updated", "data": asset.as_dict()}


@admin_router.delete("/{asset_id}")
async def delete_capability(
    asset_id: str,
    current_user: dict[str, Any] = Depends(get_current_admin_user),
) -> dict[str, Any]:
    """Delete a capability asset (admin side): offline assets only.

    Fail-closed guards:
    * assets that are still active must be taken offline first
      -> 409 capability_active_cannot_delete;
    * assets still live on the portal must be delisted first
      -> 409 capability_listed_cannot_delete (keeps portal_listings orphan-free).

    The deletion is tenant scoped: an asset id owned by another tenant is
    reported as 404, never as a silent success.
    """
    from datetime import datetime, timezone

    db = get_db()
    tenant_id = str(current_user.get("tenant_id") or "default")
    actor = str(current_user.get("user_id") or "admin")

    query = {"asset_id": asset_id, "tenant_id": tenant_id}
    row = await db[COLLECTION].find_one(query)
    if row is None:
        raise HTTPException(status_code=404, detail="capability_not_found")

    state = str(row.get("state") or row.get("status") or "active")
    if state != "offline":
        raise HTTPException(status_code=409, detail="capability_active_cannot_delete")

    listing_rows = await db["portal_listings"].find(
        {"tenant_id": tenant_id, "asset_type": "capability_asset", "asset_key": asset_id}
    ).to_list(length=10)
    if any(not item.get("unpublished_at") for item in listing_rows):
        raise HTTPException(status_code=409, detail="capability_listed_cannot_delete")

    result = await db[COLLECTION].delete_one(query)
    if not int(getattr(result, "deleted_count", 0) or 0):
        raise HTTPException(status_code=404, detail="capability_not_found")

    await _audit_write(db, {
        "tenant_id": tenant_id,
        "actor": actor,
        "action": "capability.delete",
        "target_type": "capability_asset",
        "target_id": asset_id,
        "details": {"name": row.get("name") or row.get("display_name"), "state": state},
        "created_at": datetime.now(timezone.utc),
    })

    return {"code": 0, "message": "deleted", "data": {"asset_id": asset_id}}


def _asset_to_row(asset: CapabilityAsset, *, tenant_id: str = "default") -> dict[str, Any]:
    from datetime import datetime, timezone
    return {
        "asset_id": asset.asset_id,
        "key": asset.asset_id,
        "display_name": asset.name,
        "name": asset.name,
        "endpoint": asset.endpoint,
        "method": asset.method,
        "kind": asset.kind,
        "version": str(asset.version),
        "state": asset.state,
        "status": asset.state,
        "owner_role": asset.owner_role,
        "owner": asset.owner_role,
        "a2a_exposed": bool(asset.a2a_exposed),
        "contract": asset.contract.as_dict(),
        "versions": list(asset.versions),
        "updated_at": datetime.now(timezone.utc),
        "tenant_id": tenant_id,
    }


__all__ = ["router", "admin_router"]
