"""Cost attribution buckets must show display names, not raw IDs.

Regression: the Dashboard's "成本归集维度" cards rendered opaque values
(``default:bonc-...``, ``01a1e...``, ``bonc-fd...``). The operator asked for
project title, user name, and tenant name/description instead.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.api.routes import dashboard


class _Cursor:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        return list(self._rows)


class _Collection:
    def __init__(self, rows: list[dict[str, Any]] | None = None) -> None:
        self._rows = rows or []
        self.queries: list[dict[str, Any]] = []

    def find(self, query: dict[str, Any], *args: Any, **kwargs: Any) -> _Cursor:
        self.queries.append(query)
        return _Cursor(self._rows)


class _DB:
    def __init__(self, collections: dict[str, _Collection]) -> None:
        self._collections = collections

    def __getitem__(self, name: str) -> _Collection:
        return self._collections.setdefault(name, _Collection())


def _row(**overrides: Any) -> dict[str, Any]:
    row = {
        "model_name": "m",
        "prompt_tokens": 10,
        "completion_tokens": 5,
        "tenant_id": "bonc-tenant",
        "user_id": "user-32hex",
        "project_id": "web-project-mypro",
        "created_at": "2026-11-17T00:00:00",
    }
    row.update(overrides)
    return row


@pytest.mark.asyncio
async def test_attribution_buckets_use_resolved_display_names() -> None:
    db = _DB({
        "projects": _Collection([{"_id": "web-project-mypro", "title": "myPro"}]),
        "end_users": _Collection([{"_id": "user-32hex", "name": "zhujunfeng"}]),
        # tenants._id is an internal hex32 id; usage rows carry the business
        # tenant id on the `tenant_id` field.
        "tenants": _Collection([{"_id": "tenant-internal-id", "tenant_id": "bonc-tenant", "name": "bonc"}]),
    })
    section = await dashboard._attribution_dimensions(db, "bonc-tenant", [_row()])

    assert section["projectAttribution"]["items"][0]["key"] == "myPro"
    assert section["userAttribution"]["items"][0]["key"] == "zhujunfeng"
    assert section["enterpriseAttribution"]["items"][0]["key"] == "bonc"
    # Projects / users are scoped to the tenant; tenants are resolved globally
    # by the business `tenant_id` field (not the internal hex32 _id).
    assert db._collections["projects"].queries[0].get("tenant_id") == "bonc-tenant"
    assert db._collections["end_users"].queries[0].get("tenant_id") == "bonc-tenant"
    tenant_query = db._collections["tenants"].queries[0]
    assert tenant_query == {"tenant_id": {"$in": ["bonc-tenant"]}}


@pytest.mark.asyncio
async def test_lookup_miss_keeps_raw_id_instead_of_fabricating_a_name() -> None:
    db = _DB({})
    section = await dashboard._attribution_dimensions(db, "bonc-tenant", [_row()])

    assert section["projectAttribution"]["items"][0]["key"] == "web-project-mypro"
    assert section["userAttribution"]["items"][0]["key"] == "user-32hex"
    assert section["enterpriseAttribution"]["items"][0]["key"] == "bonc-tenant"


@pytest.mark.asyncio
async def test_unassigned_dimension_stays_unassigned() -> None:
    db = _DB({})
    section = await dashboard._attribution_dimensions(
        db, "bonc-tenant", [_row(project_id="", user_id="", tenant_id="")]
    )
    # Project / user have no data source -> honest 未分配 bucket. The
    # enterprise dimension intentionally falls back to the query scope's
    # tenant_id (008 tenant isolation), so it is still assigned.
    assert section["projectAttribution"]["items"][0]["key"] == dashboard.UNASSIGNED
    assert section["projectAttribution"]["available"] is False
    assert section["userAttribution"]["items"][0]["key"] == dashboard.UNASSIGNED
    assert section["userAttribution"]["available"] is False
    assert section["enterpriseAttribution"]["items"][0]["key"] == "bonc-tenant"


@pytest.mark.asyncio
async def test_default_project_bucket_resolves_to_tenant_default_title() -> None:
    """默认项目桶必须显示租户默认项目标题，而不是裸串 "default"。

    默认项目的对外契约 id 是 ``"default"``，但物理主键按租户分片为
    ``"default:<tenant_id>"``。不映射就会查不到文档，驾驶舱回显 "default"。
    """
    db = _DB({
        "projects": _Collection([
            {"_id": "default:bonc-tenant", "tenant_id": "bonc-tenant", "title": "默认项目"},
        ]),
    })
    section = await dashboard._attribution_dimensions(
        db, "bonc-tenant", [_row(project_id="default")]
    )

    assert section["projectAttribution"]["items"][0]["key"] == "默认项目"
    # The lookup uses the sharded physical id while the bucket key stays
    # the raw contract id.
    query = db._collections["projects"].queries[0]
    assert query["_id"] == {"$in": ["default:bonc-tenant"]}


@pytest.mark.asyncio
async def test_default_project_alias_does_not_leak_other_tenants() -> None:
    """默认项目别名按当前租户分片，不得跨租户命中。"""
    db = _DB({
        "projects": _Collection([
            {"_id": "default:other-tenant", "tenant_id": "other-tenant", "title": "别家默认项目"},
        ]),
    })
    section = await dashboard._attribution_dimensions(
        db, "bonc-tenant", [_row(project_id="default")]
    )

    # 查不到 → 保留原始 id（诚实原则），且查询确实带了租户边界。
    assert section["projectAttribution"]["items"][0]["key"] == "default"
    query = db._collections["projects"].queries[0]
    assert query["tenant_id"] == "bonc-tenant"
    assert query["_id"] == {"$in": ["default:bonc-tenant"]}
