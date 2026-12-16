"""请求前原子预扣与组织原子创建的回归测试。

覆盖两个 check-then-write 竞态：
* 两个并发请求各需 80 tokens、剩余 100 时只能放行一个；
* 新租户首访三副本并发只落一条 organizations 文档。
"""

from __future__ import annotations

import asyncio

import pytest

from app.core import billing, quota_policy


class _UpdateResult:
    def __init__(self, matched_count: int = 0, upserted_id=None) -> None:
        self.matched_count = matched_count
        self.upserted_id = upserted_id


class _OrgCollection:
    def __init__(self) -> None:
        self.docs: list[dict] = []
        self.indexes: list[tuple] = []

    async def create_index(self, keys, **kwargs):
        self.indexes.append((keys, kwargs))
        return "organization_tenant_id_unique"

    async def find_one(self, filter_):
        for doc in self.docs:
            if all(doc.get(key) == value for key, value in filter_.items()):
                return dict(doc)
        return None

    async def update_one(self, filter_, update, **kwargs):
        target = None
        for doc in self.docs:
            matched = True
            for key, cond in filter_.items():
                if isinstance(cond, dict) and "$lte" in cond:
                    matched = int(doc.get(key) or 0) <= cond["$lte"]
                else:
                    matched = doc.get(key) == cond
                if not matched:
                    break
            if matched:
                target = doc
                break
        if target is None and kwargs.get("upsert"):
            doc = dict(filter_)
            doc.update(update.get("$setOnInsert") or {})
            self.docs.append(doc)
            return _UpdateResult(0, upserted_id=doc.get("_id") or len(self.docs))
        if target is None:
            return _UpdateResult(0)
        for key, value in (update.get("$set") or {}).items():
            target[key] = value
        for key, value in (update.get("$inc") or {}).items():
            target[key] = int(target.get(key) or 0) + int(value)
        return _UpdateResult(1)


class _Db:
    def __init__(self) -> None:
        self.organizations = _OrgCollection()

    def __getitem__(self, name):
        return getattr(self, name)


def _seed(db, **overrides) -> None:
    db.organizations.docs.append(
        {
            "tenant_id": "t1",
            "tier": "free",
            "is_own_model": False,
            "points_unlimited": False,
            "total_points": 100,
            "used_points": 0,
            **overrides,
        }
    )


def _patch_db(monkeypatch, db) -> None:
    monkeypatch.setattr(quota_policy, "get_db", lambda: db)
    monkeypatch.setattr(billing, "get_db", lambda: db)
    monkeypatch.setattr(billing, "_ORG_TENANT_INDEX_READY", False)


@pytest.mark.asyncio
async def test_concurrent_reservations_only_one_wins(monkeypatch) -> None:
    db = _Db()
    _seed(db)
    _patch_db(monkeypatch, db)
    results = await asyncio.gather(
        quota_policy.reserve_quota_points("t1", 80),
        quota_policy.reserve_quota_points("t1", 80),
    )
    assert sorted(results) == [0, 80]
    assert db.organizations.docs[0]["used_points"] == 80
    assert db.organizations.docs[0]["reserved_points"] == 80


@pytest.mark.asyncio
async def test_reservation_clamped_to_total(monkeypatch) -> None:
    db = _Db()
    _seed(db)
    _patch_db(monkeypatch, db)
    assert await quota_policy.reserve_quota_points("t1", 1000) == 100
    assert db.organizations.docs[0]["used_points"] == 100


@pytest.mark.asyncio
async def test_own_model_skips_reservation(monkeypatch) -> None:
    db = _Db()
    _seed(db, is_own_model=True, tier="pro")
    _patch_db(monkeypatch, db)
    assert await quota_policy.reserve_quota_points("t1", 80) == 0
    assert "reserved_points" not in db.organizations.docs[0]


@pytest.mark.asyncio
async def test_organization_created_once_under_concurrency(monkeypatch) -> None:
    db = _Db()
    _patch_db(monkeypatch, db)
    await asyncio.gather(
        *(billing.get_or_create_organization("t1") for _ in range(3))
    )
    assert len(db.organizations.docs) == 1
    assert db.organizations.docs[0]["tenant_id"] == "t1"
    assert db.organizations.indexes[0][1]["unique"] is True


@pytest.mark.asyncio
async def test_assert_quota_available_does_not_reserve(monkeypatch) -> None:
    db = _Db()
    _seed(db)
    _patch_db(monkeypatch, db)

    async def _summary(tenant_id, user):
        return {
            "status": "active",
            "unlimited": False,
            "remainingPoints": 100,
            "limitingScope": "personal",
        }

    monkeypatch.setattr(quota_policy, "get_quota_summary", _summary)
    result = await quota_policy.assert_quota_available("t1", {}, est_tokens=80)

    assert "reservedTokens" not in result
    assert "reserved_points" not in db.organizations.docs[0]
    assert db.organizations.docs[0]["used_points"] == 0
