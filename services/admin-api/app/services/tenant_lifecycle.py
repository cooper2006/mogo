"""Tenant lifecycle operations at the platform layer (archived / restored / purged).

The ``tenants`` registry row is the source of truth for lifecycle state
(decision 3/15/17). Business data stays in place while a tenant is
*archived* — only the tenant's own ``organizations`` / ``org_quota_policies``
rows flip to ``disabled`` so every in-tenant check short-circuits.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status

from app.core.db import get_db
from app.core.product_edition import assert_member_limit_settable
from app.core.tenant_identity import is_reserved_tenant_id
from app.system_audit.repository import SystemAuditRepository
from app.services.tenant_registry import TENANT_COLLECTION

logger = logging.getLogger(__name__)

LIFECYCLE_AUDIT_MODULE = "platform"
LIFECYCLE_AUDIT_MODULE_LABEL = "平台租户管理"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def record_tenant_audit(tenant_id: str, actor: str, action: str, target: str, result: str, detail: dict[str, Any] | None = None) -> None:
    """Record one tenant lifecycle operation (SC-007).

    Shared by ``tenant_lifecycle`` (archive / restore / update),
    ``tenant_provisioning`` (create) and ``tenant_purge`` (purge) so every
    lifecycle transition is traceable. Audit failures are swallowed: an audit
    outage must never break the transition itself.
    """
    try:
        await SystemAuditRepository().record_management_operation({
            "tenant_id": tenant_id,
            "actor": actor,
            "category": "management",
            "module": LIFECYCLE_AUDIT_MODULE,
            "module_label": LIFECYCLE_AUDIT_MODULE_LABEL,
            "action": action,
            "target": target,
            "result": result,
            "details": detail or {},
            "status_code": 0,
        })
    except Exception:  # audit must never break a lifecycle transition
        logger.warning("failed to record lifecycle audit for %s", tenant_id, exc_info=True)


# Backwards-compatible alias: existing call sites (and tests that monkeypatch
# it) still refer to the private name.
_record_audit = record_tenant_audit


def _validate_tenant_id(tenant_id: str) -> str:
    normalized = str(tenant_id or "").strip()
    if not normalized or len(normalized) < 8 or is_reserved_tenant_id(normalized):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid tenant identifier")
    return normalized


async def _get_tenant(tenant_id: str) -> dict[str, Any]:
    db = get_db()
    tenant = await db[TENANT_COLLECTION].find_one({"tenant_id": tenant_id})
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    return tenant


async def _get_tenant_by_id(tenant_id: str) -> dict[str, Any]:
    db = get_db()
    tenant = await db[TENANT_COLLECTION].find_one({"_id": tenant_id})
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    return tenant


def _status(tenant: dict[str, Any]) -> str:
    return str(tenant.get("status") or "active")


async def _set_tenant_fields(
    tenant_id: str,
    fields: dict[str, Any],
    unset: dict[str, Any] | None = None,
    *,
    filter: dict[str, Any] | None = None,
) -> None:
    db = get_db()
    update: dict[str, Any] = {"$set": {**fields, "updated_at": _utcnow()}}
    if unset:
        update["$unset"] = unset
    query = {"_id": tenant_id}
    if filter:
        query.update(filter)
    await db[TENANT_COLLECTION].update_one(query, update)


async def _set_quota_state(tenant: dict[str, Any], state: str) -> None:
    db = get_db()
    now = _utcnow()
    tenant_id = tenant["tenant_id"]
    await db["org_quota_policies"].update_one(
        {"tenant_id": tenant_id},
        {"$set": {"status": state, "updated_at": now}},
    )
    await db["organizations"].update_one(
        {"tenant_id": tenant_id},
        {"$set": {"status": state, "updated_at": now}},
    )


async def archive_tenant(tenant_id: str, *, actor: str, reason: str = "") -> dict[str, Any]:
    """Soft-archive (T039): data stays intact, login is blocked, the tenant
    stops counting toward licensing (decision 18)."""
    normalized = _validate_tenant_id(tenant_id)
    tenant = await _get_tenant(normalized)
    current = _status(tenant)
    if current not in ("active", "disabled"):
        if current in ("archived", "purged"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Tenant is already {current}",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Tenant cannot be archived from status '{current}'",
        )

    archived_at = _utcnow()
    archive_reason = reason.strip() or "platform-archive"
    # CAS the archive: require the tenant to still be active/disabled. A purge
    # that claims the tenant (status -> purged, purge_lock -> active) between the
    # read above and this update makes matched_count == 0, so we abort instead
    # of resurrecting a deleted tenant into archived with stale quota state.
    db = get_db()
    claimed = await db[TENANT_COLLECTION].update_one(
        {
            "_id": tenant["_id"],
            "status": {"$in": ["active", "disabled"]},
            "purge_lock": {"$ne": "active"},
        },
        {
            "$set": {
                "status": "archived",
                "archived_at": archived_at,
                "archive_reason": archive_reason,
                "updated_at": _utcnow(),
            },
        },
    )
    # Real pymongo returns UpdateResult.matched_count (0 when the CAS filter
    # matched nothing); lightweight in-memory test doubles return None and have
    # already applied the update, so only reject when the driver explicitly
    # reports zero matches. This keeps the guard effective in production
    # without depending on the test double's return shape.
    if getattr(claimed, "matched_count", None) == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tenant state changed during archive (purge may have started)",
        )
    await _set_quota_state(tenant, "disabled")
    await _record_audit(normalized, actor, "archive", normalized, "success", {"reason": archive_reason})
    logger.info("archived tenant %s by %s", normalized, actor)
    return {"tenantId": normalized, "status": "archived", "archivedAt": archived_at.isoformat()}


async def restore_tenant(tenant_id: str, *, actor: str) -> dict[str, Any]:
    """Restore an archived tenant (T041): back to ``active``, data intact."""
    normalized = _validate_tenant_id(tenant_id)
    tenant = await _get_tenant(normalized)
    if _status(tenant) != "archived":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only archived tenants can be restored")
    # B2 (2026-11-16 design review): a purge may be in flight. The purge task
    # claims the tenant with a CAS on ``purge_lock``; while held, the tenant is
    # mid-purge and MUST NOT be resurrected — flipping it to active here would
    # leave an active tenant whose mongo/vector/file data was already deleted.
    if str(tenant.get("purge_lock") or "") == "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tenant purge in progress; restore is not allowed until it completes",
        )
    # DS-1: a purge may have failed *inside* the mongo phase after deleting
    # some collections. The row stays ``archived`` and the lock is released so
    # the purge can be retried, but the data is now partial — restoring here
    # would yield an active tenant with missing collections. Require a
    # successful retry (which clears these markers) before allowing restore.
    # Old tenants carry no ``purge_failed`` field and pass this check.
    if tenant.get("purge_failed") is True:
        deleted = tenant.get("purge_deleted_collections") or []
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Tenant purge failed with partially deleted data; "
                f"retry the purge before restore (deleted_collections={deleted!r}, "
                f"failed_at={tenant.get('purge_failed_at')!r})"
            ),
        )

    # CAS the restore itself: require status=archived, no active purge lock and
    # no recorded purge failure. A purge that claimed the lock (or stamped a
    # failure) between the read above and this update makes matched_count==0,
    # so we abort instead of racing it. ``$ne: True`` also matches legacy rows
    # with no field at all, so this is safe for pre-DS-1 data.
    db = get_db()
    claimed = await db[TENANT_COLLECTION].update_one(
        {"_id": tenant["_id"], "status": "archived", "purge_lock": {"$ne": "active"},
         "purge_failed": {"$ne": True}},
        {"$set": {"status": "active", "updated_at": _utcnow()},
         "$unset": {"archived_at": "", "archive_reason": ""}},
    )
    # Real pymongo returns UpdateResult.matched_count (0 when the CAS filter
    # matched nothing); the lightweight in-memory test double returns None and
    # has already applied the update, so only reject when the driver explicitly
    # reports zero matches. This keeps the guard effective in production
    # without depending on the test double's return shape.
    matched = getattr(claimed, "matched_count", None)
    if matched is not None and matched == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tenant state changed during restore (purge may have started)",
        )
    await _set_quota_state(tenant, "active")
    await _record_audit(normalized, actor, "restore", normalized, "success")
    return {"tenantId": normalized, "status": "active"}


async def update_tenant(
    tenant_id: str,
    *,
    actor: str,
    name: str | None = None,
    status_target: str | None = None,
    member_limit: int | None | str = None,
) -> dict[str, Any]:
    """PATCH fields (T025): rename, toggle active/disabled, set member limit.

    ``member_limit`` sent as the literal string ``"null"`` clears the cap
    (the wire format cannot express an absent int reliably through all
    front-end tooling, so we accept the string form as well).
    """
    normalized = _validate_tenant_id(tenant_id)
    tenant = await _get_tenant(normalized)
    current = _status(tenant)

    fields: dict[str, Any] = {}
    if name is not None:
        clean_name = name.strip()
        if len(clean_name) < 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="name must not be empty")
        fields["name"] = clean_name

    if status_target is not None:
        if status_target not in ("active", "disabled"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="status must be active or disabled")
        if current not in ("active", "disabled"):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Lifecycle tenant cannot be enabled/disabled")
        if status_target != current:
            await _set_quota_state(tenant, status_target)
        fields["status"] = status_target

    if member_limit is not None:
        if member_limit == "null":
            fields["member_limit"] = None
        else:
            # Community tenants are unlimited by edition; refuse the cap on the
            # way in instead of writing a value the read side would ignore.
            # Clearing (the "null" branch above) stays allowed.
            await assert_member_limit_settable(normalized)
            try:
                value = int(member_limit)
                if value < 0:
                    raise ValueError()
            except (TypeError, ValueError):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="memberLimit must be a non-negative integer or null")
            fields["member_limit"] = value

    if not fields:
        return await tenant_view(tenant)

    await _set_tenant_fields(str(tenant["_id"]), fields)
    action = "update"
    detail = {k: v for k, v in fields.items()}
    await _record_audit(normalized, actor, action, normalized, "success", detail)
    updated = await _get_tenant(normalized)
    return await tenant_view(updated)


async def tenant_view(tenant: dict[str, Any]) -> dict[str, Any]:
    """Lifecycle-only view (T027): no member counts, no usage numbers."""
    def fmt(value: Any) -> str:
        if not isinstance(value, datetime):
            return ""
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()

    member_limit = tenant.get("member_limit")
    return {
        "tenantId": str(tenant.get("tenant_id") or ""),
        "name": str(tenant.get("name") or ""),
        "status": _status(tenant),
        "edition": str(tenant.get("edition") or "community"),
        "adminUsername": str(tenant.get("admin_username") or ""),
        "memberLimit": int(member_limit) if member_limit is not None else None,
        "createdAt": fmt(tenant.get("created_at")),
        "createdBy": str(tenant.get("created_by") or ""),
        "archivedAt": fmt(tenant.get("archived_at")),
        "archiveReason": str(tenant.get("archive_reason") or ""),
        "purgedAt": fmt(tenant.get("purged_at")),
    }


async def active_tenant_count() -> int:
    """T043/decision 18: the licensing count.

    Only tenants with ``status == "active"`` are counted — disabled and
    archived tenants do not occupy a license slot. The spec (T043) fixes
    the filter to exactly ``{"status": "active"}``.
    """
    db = get_db()
    return await db[TENANT_COLLECTION].count_documents({"status": "active"})
