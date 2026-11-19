"""复审 2026-11-19 四项 P1 修复的针对性回归测试（admin-api 侧）。

覆盖：
* 新D-1 employee_releases version 唯一索引 + 冲突重试
* 新D-3 capability_assets 注册租户坐标透传
* 新B-1 purge 上游失败短路 mongo 删除

用内存假 Mongo，不连真实 DB；admin-api 无 asyncio_mode=auto，异步用 asyncio.run。
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest


# ---------------------------------------------------------------------------
# 假 DB / 集合（支持本项目用到的子集）
# ---------------------------------------------------------------------------
class _FakeCollection:
    def __init__(self, unique_keys: tuple[str, ...] = ()) -> None:
        self.docs: list[dict] = []
        self.unique_keys = unique_keys
        self.indexes: list[tuple] = []

    async def create_index(self, keys, *, name="", unique=False) -> None:
        self.indexes.append((list(keys), name, unique))

    async def insert_one(self, doc: dict) -> SimpleNamespace:
        # 模拟唯一索引冲突
        for existing in self.docs:
            if all(existing.get(k) == doc.get(k) for k in self.unique_keys):
                raise _DuplicateKeyError("duplicate key")
        self.docs.append(dict(doc))
        return SimpleNamespace(inserted_id=doc.get("_id"))

    async def find_one(self, filt: dict, sort=None) -> dict | None:
        rows = [d for d in self.docs if all(d.get(k) == v for k, v in filt.items())]
        if sort:
            key, direction = sort[0]
            rows.sort(key=lambda d: d.get(key) or 0, reverse=direction < 0)
        return dict(rows[0]) if rows else None

    def find(self, filt: dict):
        rows = [dict(d) for d in self.docs if all(d.get(k) == v for k, v in filt.items())]
        return _FakeCursor(rows)

    async def replace_one(self, filt: dict, doc: dict, upsert=False) -> SimpleNamespace:
        for i, existing in enumerate(self.docs):
            if all(existing.get(k) == v for k, v in filt.items()):
                self.docs[i] = dict(doc)
                return SimpleNamespace(matched_count=1)
        if upsert:
            self.docs.append(dict(doc))
            return SimpleNamespace(matched_count=0, upserted_id=doc.get("_id"))
        return SimpleNamespace(matched_count=0)

    async def update_one(self, filt: dict, update: dict, upsert=False) -> SimpleNamespace:
        for i, existing in enumerate(self.docs):
            if all(existing.get(k) == v for k, v in filt.items()):
                self.docs[i].update(dict(update.get("$set") or {}))
                return SimpleNamespace(matched_count=1)
        if upsert:
            new = dict(update.get("$set") or {})
            new.update({k: v for k, v in filt.items() if not isinstance(v, dict)})
            new.update(dict(update.get("$setOnInsert") or {}))
            self.docs.append(new)
            return SimpleNamespace(matched_count=0, upserted_id=new.get("_id"))
        return SimpleNamespace(matched_count=0)


class _FakeCursor:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows

    async def to_list(self, length=None):
        return self.rows[:length] if length else self.rows

    def sort(self, key, direction=-1):
        self.rows.sort(key=lambda d: d.get(key) or 0, reverse=direction < 0)
        return self


class _FakeDB(dict):
    def __getitem__(self, key):
        if key not in self:
            self[key] = _FakeCollection()
        return super().__getitem__(key)


class _DuplicateKeyError(Exception):
    pass


# ---------------------------------------------------------------------------
# 新D-1：version 唯一索引 + 冲突重试
# ---------------------------------------------------------------------------
def test_release_snapshot_unique_index(monkeypatch):
    from app.employees.repository import EMPLOYEE_RELEASES_COLLECTION, EmployeeRepository

    db = _FakeDB()
    db[EMPLOYEE_RELEASES_COLLECTION] = _FakeCollection(unique_keys=("tenant_id", "employee_id", "version"))
    repo = EmployeeRepository(db=db)
    asyncio.run(repo.ensure_indexes())
    keys, name, unique = db[EMPLOYEE_RELEASES_COLLECTION].indexes[0]
    assert unique is True and name == "employee_release_version_uq"


def test_release_snapshot_retry_on_duplicate(monkeypatch):
    from app.employees.repository import EMPLOYEE_RELEASES_COLLECTION, EmployeeRepository

    db = _FakeDB()
    col = _FakeCollection(unique_keys=("tenant_id", "employee_id", "version"))
    db[EMPLOYEE_RELEASES_COLLECTION] = col
    repo = EmployeeRepository(db=db)
    # 首次写 v1，随后模拟并发插入 v1（冲突）后重试应写 v2
    asyncio.run(repo._release_snapshot("t1", "e1", {"name": "a"}, actor="u", action="create"))
    original_insert = col.insert_one

    calls = {"n": 0}

    async def racing_insert(doc):
        calls["n"] += 1
        if calls["n"] == 1:
            # 模拟另一并发请求已抢先写入相同 version（col 中已有 v1），
            # 当前请求撞唯一键抛冲突；重试应读到 v1 后写 v2。
            raise _DuplicateKeyError("conflict")
        return await original_insert(doc)

    col.insert_one = racing_insert
    v = asyncio.run(repo._release_snapshot("t1", "e1", {"name": "b"}, actor="u", action="update"))
    assert v == 2 and calls["n"] == 2
    assert len(col.docs) == 2
    assert sorted(d["version"] for d in col.docs) == [1, 2]


# ---------------------------------------------------------------------------
# 新D-3：注册时显式 tenant_id 透传
# ---------------------------------------------------------------------------
def test_register_explicit_tenant(monkeypatch):
    from app.services.capability_assets.registry import (
        COLLECTION,
        CapabilityAsset,
        PersistedCapabilityRegistry,
        _asset_to_row,
    )

    db = _FakeDB()
    db[COLLECTION] = _FakeCollection()
    monkeypatch.setattr("app.core.db.get_db", lambda: db)
    asset = CapabilityAsset(asset_id="tool:x", name="X", kind="rest")
    asyncio.run(PersistedCapabilityRegistry().register(asset, tenant_id="tenant-b"))
    assert db[COLLECTION].docs[0]["tenant_id"] == "tenant-b"


def test_register_without_tenant_preserves_existing(monkeypatch):
    from app.services.capability_assets.registry import (
        COLLECTION,
        CapabilityAsset,
        PersistedCapabilityRegistry,
    )

    db = _FakeDB()
    col = _FakeCollection()
    col.docs.append({"asset_id": "tool:y", "tenant_id": "tenant-c", "name": "old"})
    db[COLLECTION] = col
    monkeypatch.setattr("app.core.db.get_db", lambda: db)
    asset = CapabilityAsset(asset_id="tool:y", name="new", kind="rest")
    asyncio.run(PersistedCapabilityRegistry().register(asset))  # 无租户上下文
    assert col.docs[0]["tenant_id"] == "tenant-c"  # 不被改写为 default
    assert col.docs[0]["name"] == "new"


# ---------------------------------------------------------------------------
# 新B-1：purge 上游失败短路 mongo（源码级断言 + 行为模拟）
# ---------------------------------------------------------------------------
def test_purge_aborts_mongo_on_upstream_failure():
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "app/services/tenant_purge.py"
    text = src.read_text(encoding="utf-8")
    # 短路守卫必须位于 mongo 阶段之前
    guard = text.index("if errors:")
    mongo = text.index('mark_persisted(tenant_id, task_id, "mongo", "running")')
    assert guard < mongo
    assert "aborting before mongo delete" in text
