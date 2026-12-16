"""append_messages：原子序号分配与部分重叠幂等回归测试。

原实现用 max(seq)+1 读后写分配序号（并发撞唯一序号索引），且幂等只比较
count_documents >= len(message_ids)（部分重叠重发会重插已存在的 message_id）。
这里用内存 fake 同时模拟 Mongo 的原子 $inc、message_id 与 (session,seq) 唯一索引。
"""
from __future__ import annotations

import asyncio

import pytest

from app.services import session_persistence_service as sps

SESSION_ID = "507f1f77bcf86cd799439011a1b2c3d4"
USER_ID = "u1"
TENANT_ID = "tenant"


class _DuplicateKey(Exception):
    """模拟 pymongo DuplicateKeyError（message_id / seq 唯一索引）。"""


class _Cursor:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = list(rows)

    def sort(self, *_a, **_k):
        return self

    def limit(self, _n):
        return self

    async def to_list(self, length=None):
        return list(self._rows)[: (length or len(self._rows))]

    def __aiter__(self):
        self._iterator = iter(self._rows)
        return self

    async def __anext__(self):
        try:
            return next(self._iterator)
        except StopIteration as exc:
            raise StopAsyncIteration from exc


def _match(doc: dict, query: dict) -> bool:
    for key, cond in query.items():
        if key == "$or":
            if not any(_match(doc, branch) for branch in cond):
                return False
            continue
        if key == "$and":
            if not all(_match(doc, branch) for branch in cond):
                return False
            continue
        value = doc.get(key)
        if isinstance(cond, dict) and any(k.startswith("$") for k in cond):
            for op, expected in cond.items():
                if op == "$in" and value not in expected:
                    return False
                if op == "$ne" and value == expected:
                    return False
                if op == "$exists" and bool(expected) != (key in doc):
                    return False
        elif str(value) != str(cond):
            return False
    return True


class _Collection:
    def __init__(self, docs: list[dict] | None = None, unique_keys=()) -> None:
        self.docs: list[dict] = list(docs or [])
        self.unique_keys = tuple(unique_keys)

    def find(self, query: dict) -> _Cursor:
        return _Cursor([d for d in self.docs if _match(d, query)])

    async def find_one(self, query: dict, sort=None):
        rows = [d for d in self.docs if _match(d, query)]
        if sort:
            field, direction = sort[0]
            rows.sort(key=lambda d: d.get(field) or 0, reverse=direction < 0)
        # Mongo 的 find_one 返回独立文档，不会随后续 $inc 一起变化。
        return dict(rows[0]) if rows else None

    async def update_one(self, query: dict, update: dict, upsert: bool = False):
        doc = next((d for d in self.docs if _match(d, query)), None)
        if doc is None:
            if not upsert:
                return None
            doc = {k: v for k, v in query.items() if not k.startswith("$")}
            doc.update(update.get("$setOnInsert", {}))
            self.docs.append(doc)
        for field, value in update.get("$max", {}).items():
            current = doc.get(field)
            if current is None or value > current:
                doc[field] = value
        for field, delta in update.get("$inc", {}).items():
            doc[field] = int(doc.get(field) or 0) + int(delta)
        doc.update(update.get("$set", {}))
        return doc

    async def find_one_and_update(self, query: dict, update: dict, return_document=None):
        # 无内部 await：模拟 Mongo 服务端原子 $inc。
        doc = next((d for d in self.docs if _match(d, query)), None)
        if doc is None:
            return None
        for field, delta in update.get("$inc", {}).items():
            doc[field] = int(doc.get(field) or 0) + int(delta)
        return doc

    async def insert_many(self, docs: list[dict]):
        for doc in docs:
            for keys in self.unique_keys:
                value = tuple(doc.get(k) for k in keys)
                if any(all(existing.get(k) == v for k, v in zip(keys, value)) for existing in self.docs):
                    raise _DuplicateKey(f"duplicate {keys}: {value}")
            self.docs.append(dict(doc))

    async def update_many(self, *_a, **_k):
        return None

    async def count_documents(self, query: dict):
        return sum(1 for d in self.docs if _match(d, query))


class _Database(dict):
    def __getitem__(self, name: str):
        if name not in self:
            super().__setitem__(name, _Collection())
        return super().__getitem__(name)

    def __getattr__(self, name: str):
        return self[name]


def _session(**overrides) -> dict:
    doc = {
        "_id": SESSION_ID,
        "user_id": USER_ID,
        "tenant_id": TENANT_ID,
        "message_count": 0,
        "title": "t",
    }
    doc.update(overrides)
    return doc


def _message(message_id: str, content: str = "hi") -> dict:
    return {"role": "user", "content": content, "message_id": message_id}


@pytest.fixture
def fake_db(monkeypatch):
    db = _Database()
    monkeypatch.setattr(sps, "get_db", lambda: db)
    monkeypatch.setattr("app.core.tenant.add_tenant_scope", lambda q, _m=None: q)
    monkeypatch.setattr("app.core.tenant.resolve_tenant_id", lambda t: t)
    return db


def _prepare(db, session: dict, messages: list[dict] | None = None) -> None:
    db["chat_sessions"] = _Collection([session])
    db["chat_messages"] = _Collection(
        messages or [], unique_keys=(("message_id",), ("session_id", "seq"))
    )


async def test_append_messages_allocates_unique_sequences_under_concurrency(fake_db):
    """两个并发 append 不能再读到相同 max(seq)：各自拿到一个唯一序号。"""
    _prepare(fake_db, _session())
    svc = sps.session_persistence_service

    await asyncio.gather(
        svc.append_messages(session_id=SESSION_ID, user_id=USER_ID, tenant_id=TENANT_ID,
                            messages=[_message("m1", "a")]),
        svc.append_messages(session_id=SESSION_ID, user_id=USER_ID, tenant_id=TENANT_ID,
                            messages=[_message("m2", "b")]),
    )

    rows = fake_db["chat_messages"].docs
    assert {r["message_id"] for r in rows} == {"m1", "m2"}
    assert sorted(r["seq"] for r in rows) == [1, 2]
    assert fake_db["chat_sessions"].docs[0]["next_message_seq"] == 2


async def test_append_messages_partial_overlap_only_inserts_missing(fake_db):
    """[A,C] 后重发 [A,B,C] 只应插入 B，不能再撞 message_id 唯一索引。"""
    existing = [
        {"session_id": SESSION_ID, "user_id": USER_ID, "tenant_id": TENANT_ID,
         "message_id": "A", "seq": 1, "role": "user", "content": "a", "message_type": "normal"},
        {"session_id": SESSION_ID, "user_id": USER_ID, "tenant_id": TENANT_ID,
         "message_id": "C", "seq": 2, "role": "user", "content": "c", "message_type": "normal"},
    ]
    _prepare(fake_db, _session(message_count=2, next_message_seq=2), existing)

    result = await sps.session_persistence_service.append_messages(
        session_id=SESSION_ID, user_id=USER_ID, tenant_id=TENANT_ID,
        messages=[_message("A"), _message("B"), _message("C")],
    )

    rows = fake_db["chat_messages"].docs
    assert {r["message_id"] for r in rows} == {"A", "B", "C"}
    assert next(r["seq"] for r in rows if r["message_id"] == "B") == 3
    assert {r["message_id"]: r["seq"] for r in rows if r["message_id"] in {"A", "C"}} == {"A": 1, "C": 2}
    assert result["message_count"] == 3


async def test_append_messages_seeds_sequence_from_legacy_messages(fake_db):
    """历史消息已推进 seq 但会话计数缺失时，新消息不能复用旧序号。"""
    existing = [
        {"session_id": SESSION_ID, "user_id": USER_ID, "tenant_id": TENANT_ID,
         "message_id": "old1", "seq": 1, "role": "user", "content": "a", "message_type": "normal"},
        {"session_id": SESSION_ID, "user_id": USER_ID, "tenant_id": TENANT_ID,
         "message_id": "old2", "seq": 2, "role": "user", "content": "b", "message_type": "normal"},
    ]
    _prepare(fake_db, _session(message_count=2), existing)  # 无 next_message_seq

    await sps.session_persistence_service.append_messages(
        session_id=SESSION_ID, user_id=USER_ID, tenant_id=TENANT_ID,
        messages=[_message("new")],
    )

    assert next(r["seq"] for r in fake_db["chat_messages"].docs if r["message_id"] == "new") == 3


async def test_append_messages_fully_duplicate_batch_is_noop(fake_db):
    """整批重发直接返回，不分配新序号、不新增消息。"""
    existing = [
        {"session_id": SESSION_ID, "user_id": USER_ID, "tenant_id": TENANT_ID,
         "message_id": "A", "seq": 1, "role": "user", "content": "a", "message_type": "normal"},
    ]
    _prepare(fake_db, _session(message_count=1), existing)

    await sps.session_persistence_service.append_messages(
        session_id=SESSION_ID, user_id=USER_ID, tenant_id=TENANT_ID,
        messages=[_message("A")],
    )

    assert len(fake_db["chat_messages"].docs) == 1
    assert "next_message_seq" not in fake_db["chat_sessions"].docs[0]