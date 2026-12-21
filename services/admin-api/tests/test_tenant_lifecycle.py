"""Tests for the tenant lifecycle service (Phase 7–8): T039 / T041 / T043 / T050.

Uses an in-memory fake of ``get_db`` so no MongoDB is required. The fake only
implements the handful of operations ``tenant_lifecycle`` performs.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core import product_edition
from app.services import tenant_lifecycle


def _matches(doc: dict, flt: dict | None) -> bool:
    if not flt:
        return True
    for key, value in flt.items():
        actual = doc.get(key)
        if isinstance(value, dict) and "$ne" in value:
            # Match pymongo's $ne semantics (used by the purge-lock CAS guard).
            if actual == value["$ne"]:
                return False
        elif isinstance(value, dict) and "$in" in value:
            if actual not in value["$in"]:
                return False
        elif actual != value:
            return False
    return True


class _MemCol:
    def __init__(self) -> None:
        self.docs: list[dict] = []

    async def find_one(self, flt, *args, **kwargs):
        for doc in self.docs:
            if _matches(doc, flt):
                return dict(doc)
        return None

    async def update_one(self, flt, update, upsert=False):
        for doc in self.docs:
            if _matches(doc, flt):
                doc.update(update.get("$set", {}))
                for key in (update.get("$unset") or {}):
                    doc.pop(key, None)
                return
        if upsert:
            new_doc = dict(flt)
            new_doc.update(update.get("$set", {}))
            self.docs.append(new_doc)

    async def count_documents(self, flt) -> int:
        return sum(1 for doc in self.docs if _matches(doc, flt))

    async def delete_many(self, flt):
        class _Result:
            deleted_count = 0

        before = len(self.docs)
        self.docs = [doc for doc in self.docs if not _matches(doc, flt)]
        result = _Result()
        result.deleted_count = before - len(self.docs)
        return result


class _Mem:
    def __init__(self) -> None:
        self.collections: dict[str, _MemCol] = {}

    def __getitem__(self, name: str) -> _MemCol:
        return self.collections.setdefault(name, _MemCol())


def _patch(monkeypatch, mem: _Mem) -> None:
    monkeypatch.setattr(tenant_lifecycle, "get_db", lambda: mem)
    # ``update_tenant`` calls ``assert_member_limit_settable`` (product_edition),
    # which resolves the organizations row through its own get_db.
    monkeypatch.setattr(product_edition, "get_db", lambda: mem)

    async def no_audit(*args, **kwargs):
        return None

    monkeypatch.setattr(tenant_lifecycle, "_record_audit", no_audit)


def _seed(mem: _Mem, tenant_id: str = "acme-1a2b3c4d5e6f7a8b9c0d1e2f", status: str = "active") -> None:
    mem["tenants"].docs.append({"_id": "t1", "tenant_id": tenant_id, "name": "Acme", "status": status})
    mem["organizations"].docs.append({"tenant_id": tenant_id, "status": "active"})
    mem["org_quota_policies"].docs.append({"tenant_id": tenant_id, "status": "active"})


# ---------------------------------------------------------------------------
# T039 archive
# ---------------------------------------------------------------------------


def test_archive_sets_status_and_disables_config(monkeypatch) -> None:
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)

    result = asyncio.run(tenant_lifecycle.archive_tenant(mem["tenants"].docs[0]["tenant_id"], actor="platform", reason="churn"))

    assert result["status"] == "archived"
    tenant = mem["tenants"].docs[0]
    assert tenant["status"] == "archived"
    assert tenant["archive_reason"] == "churn"
    assert tenant["archived_at"] is not None
    # decisions 3/13/18: in-tenant config flips to disabled so every check short-circuits
    assert mem["organizations"].docs[0]["status"] == "disabled"
    assert mem["org_quota_policies"].docs[0]["status"] == "disabled"


def test_archive_aborts_when_tenant_state_changed_concurrently(monkeypatch) -> None:
    """CAS: if a purge claims the tenant between the read and the update, archive must abort."""
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)

    captured: list[dict] = []

    class _RacingTenantsCol(_MemCol):
        async def update_one(self, flt, update, upsert=False):
            if "$in" in flt.get("status", {}):
                # Simulate a purge that claimed the tenant right after the
                # initial read; the archive CAS filter must then miss.
                captured.append(dict(flt))
                mem["tenants"].docs[0]["status"] = "purged"
                mem["tenants"].docs[0]["purge_lock"] = "active"
                return SimpleNamespace(matched_count=0, acknowledged=True)
            return await super().update_one(flt, update, upsert)

    racing = _RacingTenantsCol()
    racing.docs = mem["tenants"].docs
    mem.collections["tenants"] = racing

    with pytest.raises(HTTPException) as exc:
        asyncio.run(tenant_lifecycle.archive_tenant(mem["tenants"].docs[0]["tenant_id"], actor="platform", reason="churn"))

    assert exc.value.status_code == 409
    # The racing purge state must not be overwritten.
    assert mem["tenants"].docs[0]["status"] == "purged"
    assert mem["tenants"].docs[0]["purge_lock"] == "active"
    assert captured and captured[0]["status"] == {"$in": ["active", "disabled"]}


def test_archive_twice_is_conflict(monkeypatch) -> None:
    mem = _Mem()
    _seed(mem, status="archived")
    _patch(monkeypatch, mem)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(tenant_lifecycle.archive_tenant(mem["tenants"].docs[0]["tenant_id"], actor="platform"))
    assert exc.value.status_code == 409


def test_archive_rejects_reserved_identifier(monkeypatch) -> None:
    mem = _Mem()
    _patch(monkeypatch, mem)
    for bad in ("__platform__", "default", "short"):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(tenant_lifecycle.archive_tenant(bad, actor="platform"))
        assert exc.value.status_code == 400


def test_archive_missing_tenant_is_404(monkeypatch) -> None:
    mem = _Mem()
    _patch(monkeypatch, mem)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(tenant_lifecycle.archive_tenant("acme-1a2b3c4d5e6f7a8b9c0d1e2f", actor="platform"))
    assert exc.value.status_code == 404


# ---------------------------------------------------------------------------
# T041 restore
# ---------------------------------------------------------------------------


def test_restore_returns_to_active_and_clears_archive_fields(monkeypatch) -> None:
    mem = _Mem()
    _seed(mem, status="archived")
    mem["organizations"].docs[0]["status"] = "disabled"
    mem["tenants"].docs[0].update({"archived_at": "2026-01-01", "archive_reason": "churn"})
    _patch(monkeypatch, mem)

    result = asyncio.run(tenant_lifecycle.restore_tenant(mem["tenants"].docs[0]["tenant_id"], actor="platform"))

    assert result["status"] == "active"
    tenant = mem["tenants"].docs[0]
    assert tenant["status"] == "active"
    assert "archived_at" not in tenant
    assert "archive_reason" not in tenant
    assert mem["organizations"].docs[0]["status"] == "active"
    assert mem["org_quota_policies"].docs[0]["status"] == "active"


def test_restore_non_archived_is_conflict(monkeypatch) -> None:
    mem = _Mem()
    _seed(mem, status="active")
    _patch(monkeypatch, mem)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(tenant_lifecycle.restore_tenant(mem["tenants"].docs[0]["tenant_id"], actor="platform"))
    assert exc.value.status_code == 409


# ---------------------------------------------------------------------------
# T043 licensing count (decision 18: archived tenants do not count)
# ---------------------------------------------------------------------------


def test_active_tenant_count_excludes_archived_and_disabled(monkeypatch) -> None:
    mem = _Mem()
    mem["tenants"].docs = [
        {"tenant_id": "t-a", "status": "active"},
        {"tenant_id": "t-b", "status": "active"},
        {"tenant_id": "t-c", "status": "disabled"},
        {"tenant_id": "t-d", "status": "archived"},
        {"tenant_id": "t-e", "status": "purged"},
    ]
    _patch(monkeypatch, mem)
    assert asyncio.run(tenant_lifecycle.active_tenant_count()) == 2


def test_archive_drops_tenant_from_licensing_count(monkeypatch) -> None:
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)
    assert asyncio.run(tenant_lifecycle.active_tenant_count()) == 1
    asyncio.run(tenant_lifecycle.archive_tenant(mem["tenants"].docs[0]["tenant_id"], actor="platform"))
    assert asyncio.run(tenant_lifecycle.active_tenant_count()) == 0


# ---------------------------------------------------------------------------
# update_tenant / tenant_view (T027/T030)
# ---------------------------------------------------------------------------


def test_update_tenant_rename_and_member_limit(monkeypatch) -> None:
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)
    view = asyncio.run(
        tenant_lifecycle.update_tenant(
            mem["tenants"].docs[0]["tenant_id"], actor="platform", name=" Renamed ", member_limit=25
        )
    )
    assert view["name"] == "Renamed"
    assert view["memberLimit"] == 25
    assert mem["tenants"].docs[0]["name"] == "Renamed"


def test_update_tenant_clears_member_limit_with_null_string(monkeypatch) -> None:
    mem = _Mem()
    _seed(mem)
    mem["tenants"].docs[0]["member_limit"] = 10
    _patch(monkeypatch, mem)
    view = asyncio.run(
        tenant_lifecycle.update_tenant(mem["tenants"].docs[0]["tenant_id"], actor="platform", member_limit="null")
    )
    assert view["memberLimit"] is None


def test_update_tenant_rejects_negative_member_limit(monkeypatch) -> None:
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(tenant_lifecycle.update_tenant(mem["tenants"].docs[0]["tenant_id"], actor="platform", member_limit=-1))
    assert exc.value.status_code == 400


def test_update_tenant_cannot_reenable_archived(monkeypatch) -> None:
    mem = _Mem()
    _seed(mem, status="archived")
    _patch(monkeypatch, mem)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(tenant_lifecycle.update_tenant(mem["tenants"].docs[0]["tenant_id"], actor="platform", status_target="active"))
    assert exc.value.status_code == 409


def test_tenant_view_exposes_no_business_metrics(monkeypatch) -> None:
    """T027: the platform console must not see member counts or usage."""
    tenant = {
        "_id": "t1",
        "tenant_id": "acme-1a2b3c4d5e6f7a8b9c0d1e2f",
        "name": "Acme",
        "status": "active",
        "edition": "enterprise",
        "admin_username": "adminA",
        "member_limit": 10,
        "created_by": "platform-admin:x",
        "member_count": 42,
        "used_points": 999,
        "total_points": 1000,
    }
    view = asyncio.run(tenant_lifecycle.tenant_view(tenant))
    assert set(view) == {
        "tenantId",
        "name",
        "status",
        "edition",
        "adminUsername",
        "memberLimit",
        "createdAt",
        "createdBy",
        "archivedAt",
        "archiveReason",
        "purgedAt",
    }
    assert "member_count" not in view
    assert "used_points" not in view


def test_tenant_view_missing_member_limit_is_none(monkeypatch) -> None:
    view = asyncio.run(
        tenant_lifecycle.tenant_view({"tenant_id": "acme-1a2b3c4d5e6f7a8b9c0d1e2f", "name": "A", "status": "active"})
    )
    assert view["memberLimit"] is None
    assert view["edition"] == "community"  # documented default


def test_restore_refused_while_purge_lock_held(monkeypatch) -> None:
    """B2: an archived tenant mid-purge must not be resurrected to active.

    The purge task claims ``purge_lock='active'`` before deleting data. While
    held, restore must refuse — otherwise an active tenant would be left with
    its mongo/vector/file data already removed.
    """
    mem = _Mem()
    _seed(mem, status="archived")
    mem["tenants"].docs[0]["purge_lock"] = "active"
    _patch(monkeypatch, mem)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(tenant_lifecycle.restore_tenant(mem["tenants"].docs[0]["tenant_id"], actor="platform"))
    assert exc.value.status_code == 409
    assert "purge in progress" in exc.value.detail or "purge" in exc.value.detail.lower()
    assert mem["tenants"].docs[0]["status"] == "archived", "tenant must stay archived during purge"
