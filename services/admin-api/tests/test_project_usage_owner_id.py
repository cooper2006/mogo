"""017 消歧回归：projects-with-usage 必须返回项目 ownerId。

前端 `resolveProjectName()` 按 (project_id, project_owner_id) 二元组回显项目名，
而 `project_view()` 不输出 owner —— 本接口补 ownerId 是唯一数据来源。
"""

from __future__ import annotations

import asyncio
import functools
from typing import Any

from app.api.routes import traffic_allocations as routes
from app.services import quota_projects as projects


def async_test(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return asyncio.run(func(*args, **kwargs))

    return wrapper


TENANT = "t-owner"
ADMIN = {"tenant_id": TENANT, "username": "admin"}


class _Cursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs

    def __aiter__(self):
        async def gen():
            for doc in self._docs:
                yield doc

        return gen()

    async def to_list(self, length: int | None = None):
        return self._docs[:length] if length else self._docs


class _Collection:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs

    def find(self, query: dict[str, Any] | None = None):
        return _Cursor([d for d in self._docs if not query or d.get("tenant_id") == query.get("tenant_id")])

    def aggregate(self, pipeline: list[dict[str, Any]]):
        return _Cursor([])  # 用量聚合不影响 ownerId 契约

    async def to_list(self, length: int | None = None):
        return self._docs[:length] if length else self._docs


class _DB:
    def __init__(self, project_docs: list[dict[str, Any]]) -> None:
        self._cols: dict[str, _Collection] = {
            "projects": _Collection(project_docs),
            routes.USER_QUOTA_POLICY_COLLECTION: _Collection([]),
            "token_usage_logs": _Collection([]),
        }

    def __getitem__(self, name: str) -> _Collection:
        return self._cols.setdefault(name, _Collection([]))


@async_test
async def test_projects_with_usage_returns_owner_id(monkeypatch) -> None:
    owner_a = "owner-a"
    owner_b = "owner-b"
    docs = [
        {"_id": "p1", "tenant_id": TENANT, "title": "P1", "user_id": owner_a, "member_user_ids": []},
        {"_id": "p2", "tenant_id": TENANT, "title": "P2", "user_id": owner_b, "member_user_ids": []},
    ]
    db = _DB(docs)
    monkeypatch.setattr(routes, "get_db", lambda: db)

    # project_view 不输出 owner，list_projects 走同一 fake db 的 projects 集合。
    monkeypatch.setattr(projects, "get_db", lambda: db)

    result = await routes.list_projects_with_usage(ADMIN)
    by_id = {item["id"]: item for item in result["items"]}

    assert by_id["p1"]["ownerId"] == owner_a
    assert by_id["p2"]["ownerId"] == owner_b
    # 创建者不落 memberUserIds（ADR-9）；ownerId 与成员口径分离。
    assert by_id["p1"]["memberUserIds"] == []


@async_test
async def test_ambiguous_project_id_leaves_owner_id_empty(monkeypatch) -> None:
    """同一 project_id 对应多个 owner 时 ownerId 必须留空（2026-12-02）。

    N1 口径下同名项目可由不同 owner 各自持有；``ownerId`` 是单值契约，
    任取一个都会让前端把 (id, owner) 二元组消歧退化成按 id 匹配，
    从而可能显示错项目名。宁可留空（前端保守回退），也不返回错的 owner。
    """
    docs = [
        {"_id": "dup", "tenant_id": TENANT, "title": "D", "user_id": "owner-a", "member_user_ids": []},
        {"_id": "dup", "tenant_id": TENANT, "title": "D", "user_id": "owner-b", "member_user_ids": []},
        {"_id": "solo", "tenant_id": TENANT, "title": "S", "user_id": "owner-c", "member_user_ids": []},
    ]
    db = _DB(docs)
    monkeypatch.setattr(routes, "get_db", lambda: db)
    monkeypatch.setattr(projects, "get_db", lambda: db)

    result = await routes.list_projects_with_usage(ADMIN)
    by_id = {item["id"]: item for item in result["items"]}

    assert by_id["dup"]["ownerId"] == ""
    assert by_id["solo"]["ownerId"] == "owner-c"
