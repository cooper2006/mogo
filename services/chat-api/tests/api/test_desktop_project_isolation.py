from __future__ import annotations

import asyncio

from app.api.endpoints import projects


def _match(document: dict, scope: dict) -> bool:
    """049：fake 集合的最小过滤语义（等值 / $in / 数组包含 / $or）。"""
    for key, value in scope.items():
        if key == "$or":
            if not any(_match(document, branch) for branch in value):
                return False
            continue
        if isinstance(value, dict) and "$in" in value:
            if document.get(key) not in value["$in"]:
                return False
            continue
        actual = document.get(key)
        if isinstance(actual, list) and not isinstance(value, list):
            if value not in actual:
                return False
            continue
        if actual != value:
            return False
    return True


class _Cursor:
    def __init__(self, documents: list[dict]) -> None:
        self._documents = documents

    def sort(self, _field: str, _direction: int):
        return self

    def __aiter__(self):
        self._iterator = iter(self._documents)
        return self

    async def __anext__(self):
        try:
            return next(self._iterator)
        except StopIteration as exc:
            raise StopAsyncIteration from exc


class _ProjectCollection:
    def __init__(self) -> None:
        self.documents: list[dict] = []

    async def update_one(self, scope: dict, update: dict, upsert: bool = False):
        document = next((item for item in self.documents if _match(item, scope)), None)
        if document is None:
            assert upsert
            document = dict(scope)
            document.update(update.get("$setOnInsert", {}))
            # pg_compat 的 INSERT ... ON CONFLICT (id) DO NOTHING：id 全局唯一。
            if any(item.get("_id") == document.get("_id") for item in self.documents):
                return None
            self.documents.append(document)
        document.update(update.get("$set", {}))
        return _UpdateResult(1)

    async def find_one(self, scope: dict):
        return next((item for item in self.documents if _match(item, scope)), None)

    def find(self, scope: dict) -> _Cursor:
        return _Cursor([item for item in self.documents if _match(item, scope)])


class _UpdateResult:
    def __init__(self, matched: int) -> None:
        self.matched_count = matched


class _Database:
    def __init__(self) -> None:
        self.projects = _ProjectCollection()



def test_projects_are_bound_to_authenticated_employee(monkeypatch) -> None:
    database = _Database()

    async def identity(authorization: str | None):
        assert authorization
        tenant_id, user_id = authorization.split(":", 1)
        return tenant_id, user_id

    monkeypatch.setattr(projects, "get_db", lambda: database)
    monkeypatch.setattr(projects, "_identity", identity)

    async def scenario() -> None:
        await projects.create_desktop_project(
            projects.DesktopProjectCreate(workspace_id="alice-workspace", title="Alice", worktree=False),
            authorization="tenant:alice",
        )
        await projects.create_desktop_project(
            projects.DesktopProjectCreate(workspace_id="bob-workspace", title="Bob", worktree=False),
            authorization="tenant:bob",
        )

        alice = await projects.list_desktop_projects(authorization="tenant:alice")
        bob = await projects.list_desktop_projects(authorization="tenant:bob")
        # 046 FR-003: 首次 list 会幂等生成 `_id = "default"` 的默认项目。
        assert sorted(item["workspace_id"] for item in alice.data) == ["", "alice-workspace"]
        assert sorted(item["workspace_id"] for item in bob.data) == ["", "bob-workspace"]
        # 多租户：默认项目物理主键按租户分片，对外仍暴露 "default"；
        # 真实项目按 user_id 隔离。
        assert {item["_id"] for item in alice.data} == {"default", "alice-workspace"}
        assert {item["_id"] for item in bob.data} == {"default", "bob-workspace"}
        assert [item["status"] for item in alice.data] == ["active", "active"]

    asyncio.run(scenario())


def test_each_tenant_gets_its_own_default_project(monkeypatch) -> None:
    """回归：第二个租户访问 /projects 不再 E11000，各自看到自己的默认项目。

    Mongo `_id` 集合级全局唯一，早期用裸 ``"default"`` 当物理主键，第二个租户
    upsert 匹配不到却试图 INSERT 同 _id 文档 → DuplicateKeyError → 500。
    """
    database = _Database()

    async def identity(authorization: str | None):
        assert authorization
        tenant_id, user_id = authorization.split(":", 1)
        return tenant_id, user_id

    monkeypatch.setattr(projects, "get_db", lambda: database)
    monkeypatch.setattr(projects, "_identity", identity)

    async def scenario() -> None:
        first = await projects.list_desktop_projects(authorization="tenant-a:alice")
        second = await projects.list_desktop_projects(authorization="tenant-b:bob")
        assert {item["_id"] for item in first.data} == {"default"}
        assert {item["_id"] for item in second.data} == {"default"}
        assert all(item["tenant_id"] == "tenant-a" for item in first.data)
        assert all(item["tenant_id"] == "tenant-b" for item in second.data)
        defaults = [d for d in database.projects.documents if d.get("is_default")]
        assert len(defaults) == 2
        assert {d["_id"] for d in defaults} == {
            projects._default_project_doc_id("tenant-a"),
            projects._default_project_doc_id("tenant-b"),
        }

    asyncio.run(scenario())


def test_same_workspace_id_across_tenants_is_isolated(monkeypatch) -> None:
    """回归：两个租户用同一个客户端可控 workspace_id 建项目不再撞 E11000。

    旧实现把 workspace_id 直接写进全局 _id；pg_compat 下第二次 INSERT 被静默
    跳过，租户 B 拿不到自己的项目。物理主键须带 (tenant, user) 分片。
    """
    database = _Database()

    async def identity(authorization: str | None):
        tenant_id, user_id = authorization.split(":", 1)
        return tenant_id, user_id

    monkeypatch.setattr(projects, "get_db", lambda: database)
    monkeypatch.setattr(projects, "_identity", identity)

    async def scenario() -> None:
        first = await projects.create_desktop_project(
            projects.DesktopProjectCreate(workspace_id="shared", title="Alice shared", worktree=False),
            authorization="tenant-a:alice",
        )
        second = await projects.create_desktop_project(
            projects.DesktopProjectCreate(workspace_id="shared", title="Bob shared", worktree=False),
            authorization="tenant-b:bob",
        )
        assert first.code == 0 and second.code == 0
        # 对外契约不变：id 仍是客户端原始 workspace_id。
        assert first.data["_id"] == second.data["_id"] == "shared"
        assert first.data["title"] == "Alice shared"
        assert second.data["title"] == "Bob shared"

        alice = await projects.list_desktop_projects(authorization="tenant-a:alice")
        bob = await projects.list_desktop_projects(authorization="tenant-b:bob")
        assert sorted(item["workspace_id"] for item in alice.data) == ["", "shared"]
        assert sorted(item["workspace_id"] for item in bob.data) == ["", "shared"]

        real = [d for d in database.projects.documents if not d.get("is_default")]
        assert len(real) == 2
        assert {d["_id"] for d in real} == {
            projects._project_doc_id("tenant-a", "alice", "shared"),
            projects._project_doc_id("tenant-b", "bob", "shared"),
        }

        # 按外部 workspace_id patch 只影响对应租户的文档。
        patched = await projects.patch_project(
            "shared", projects.ProjectPatch(status="archived"), authorization="tenant-b:bob"
        )
        assert patched.code == 0
        by_id = {d["_id"]: d for d in real}
        assert by_id[projects._project_doc_id("tenant-a", "alice", "shared")]["status"] == "active"
        assert by_id[projects._project_doc_id("tenant-b", "bob", "shared")]["status"] == "archived"

    asyncio.run(scenario())
