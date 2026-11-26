"""066 偏好存储：版本乐观锁、并发首写、CAS 失败与读取降级。"""

from __future__ import annotations

import asyncio

import pytest

from app.capability_preferences import store as store_module
from app.capability_preferences.document import parse_document
from app.capability_preferences.store import (
    COLLECTION,
    CapabilityPreferenceStore,
    PreferenceConflict,
)


class UpdateResult:
    def __init__(self, matched_count: int) -> None:
        self.matched_count = matched_count


class DuplicateKeyError(Exception):
    pass


class FakeCollection:
    """只实现 store 用到的三个动作，行为对齐 Mongo 语义。"""

    def __init__(self) -> None:
        self.docs: list[dict] = []
        self.after_find = None
        self.insert_error: Exception | None = None

    def _match(self, doc: dict, filters: dict) -> bool:
        return all(doc.get(key) == value for key, value in filters.items())

    async def find_one(self, filters: dict):
        found = next((doc for doc in self.docs if self._match(doc, filters)), None)
        result = dict(found) if found is not None else None
        if self.after_find is not None:
            self.after_find()
        return result

    async def insert_one(self, payload: dict) -> None:
        if self.insert_error is not None:
            raise self.insert_error
        if any(self._match(doc, {"tenant_id": payload["tenant_id"], "user_id": payload["user_id"]}) for doc in self.docs):
            raise DuplicateKeyError("E11000 duplicate key")
        self.docs.append(dict(payload))

    async def update_one(self, filters: dict, update: dict) -> UpdateResult:
        for doc in self.docs:
            if self._match(doc, filters):
                doc.update(update["$set"])
                return UpdateResult(1)
        return UpdateResult(0)


class FakeDB:
    def __init__(self) -> None:
        self.collections: dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        return self.collections.setdefault(name, FakeCollection())


def _install(monkeypatch, db: FakeDB) -> CapabilityPreferenceStore:
    monkeypatch.setattr(store_module, "get_db", lambda: db)
    return CapabilityPreferenceStore()


def _save(store, *, version: int, preferences: dict | None = None):
    return asyncio.run(store.save(
        tenant_id="t1", user_id="u1",
        document=parse_document(preferences or {"plugins": {"enabled": ["p1"]}}),
        expected_version=version,
    ))


def test_first_write_inserts_at_version_one(monkeypatch):
    db = FakeDB()
    store = _install(monkeypatch, db)
    _save(store, version=0)
    document = db[COLLECTION].docs[0]
    assert document["tenant_id"] == "t1"
    assert document["user_id"] == "u1"
    assert document["version"] == 1
    assert document["preferences"]["plugins"] == {"enabled": ["p1"], "modes": {}}
    assert document["updated_at"]


def test_second_write_bumps_the_version(monkeypatch):
    db = FakeDB()
    store = _install(monkeypatch, db)
    _save(store, version=0)
    _save(store, version=1, preferences={"memory": {"scopes": ["personal"]}})
    document = db[COLLECTION].docs[0]
    assert document["version"] == 2
    assert document["preferences"]["memory"]["scopes"] == ["personal"]


def test_stale_expected_version_is_a_conflict(monkeypatch):
    db = FakeDB()
    store = _install(monkeypatch, db)
    _save(store, version=0)
    with pytest.raises(PreferenceConflict) as conflict:
        _save(store, version=0)
    assert conflict.value.status_code == 409
    assert conflict.value.current_version == 1
    assert db[COLLECTION].docs[0]["version"] == 1


def test_lost_compare_and_set_is_a_conflict(monkeypatch):
    db = FakeDB()
    store = _install(monkeypatch, db)
    _save(store, version=0)
    collection = db[COLLECTION]
    # 模拟"读到 v1 之后另一路把它改成 v2"：CAS 过滤器命中不到。
    collection.after_find = lambda: collection.docs[0].update({"version": 2})
    with pytest.raises(PreferenceConflict) as conflict:
        _save(store, version=1)
    assert conflict.value.current_version == 1


def test_concurrent_first_write_is_a_conflict(monkeypatch):
    db = FakeDB()
    store = _install(monkeypatch, db)
    db[COLLECTION].insert_error = DuplicateKeyError("E11000 duplicate key")
    with pytest.raises(PreferenceConflict) as conflict:
        _save(store, version=0)
    assert conflict.value.current_version == 0


def test_read_failures_degrade_to_no_preference(monkeypatch):
    def broken():
        raise RuntimeError("mongo down")

    monkeypatch.setattr(store_module, "get_db", broken)
    store = CapabilityPreferenceStore()
    assert asyncio.run(store.load_raw("t1", "u1")) is None
    assert asyncio.run(store.load("t1", "u1")).plugins.enabled == []


def test_preferences_are_scoped_by_tenant_and_user(monkeypatch):
    db = FakeDB()
    store = _install(monkeypatch, db)
    _save(store, version=0)
    other_tenant = asyncio.run(store.load("t2", "u1"))
    other_user = asyncio.run(store.load("t1", "u2"))
    assert other_tenant.plugins.enabled == []
    assert other_user.plugins.enabled == []
    assert asyncio.run(store.load("t1", "u1")).plugins.enabled == ["p1"]
