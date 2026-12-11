"""045 资产中心：能力资产删除端点（``DELETE /api/v1/capabilities/{asset_id}``）。

覆盖 fail-closed 三档与租户隔离：

* 资产不存在 / 跨租户 → 404 ``capability_not_found``
* ``state != offline`` → 409 ``capability_active_cannot_delete``
* 门户在架（``portal_listings`` 有未 ``unpublished_at`` 行）
  → 409 ``capability_listed_cannot_delete``
* 已下线且门户未在架 → 200 ``deleted``，行被移除且写入审计

后端契约见 ``services/admin-api/app/api/routes/capability_assets.py``。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_current_admin_user
from app.api.routes import capability_assets

TENANT = "default"


def _matches(doc: dict, filt: dict) -> bool:
    for key, value in filt.items():
        if doc.get(key) != value:
            return False
    return True


class _FakeCursor:
    def __init__(self, docs: list[dict]) -> None:
        self._docs = docs

    async def to_list(self, length: int | None = None) -> list[dict]:
        return self._docs[:length] if length else list(self._docs)


class FakeCollection:
    def __init__(self, name: str) -> None:
        self.name = name
        self.docs: list[dict] = []

    def find(self, filt: dict, projection: dict | None = None) -> _FakeCursor:
        return _FakeCursor([dict(d) for d in self.docs if _matches(d, filt)])

    async def find_one(self, filt: dict) -> dict | None:
        for doc in self.docs:
            if _matches(doc, filt):
                return dict(doc)
        return None

    async def delete_one(self, filt: dict) -> SimpleNamespace:
        for index, doc in enumerate(self.docs):
            if _matches(doc, filt):
                self.docs.pop(index)
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)

    async def insert_one(self, doc: dict) -> SimpleNamespace:
        self.docs.append(dict(doc))
        return SimpleNamespace(inserted_id=doc.get("_id"))


class FakeDB:
    def __init__(self) -> None:
        self._collections: dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        return self._collections.setdefault(name, FakeCollection(name))


def _seed_asset(
    db: FakeDB,
    *,
    asset_id: str,
    state: str = "active",
    tenant_id: str = TENANT,
) -> None:
    db["capability_assets"].docs.append(
        {
            "asset_id": asset_id,
            "tenant_id": tenant_id,
            "name": f"资产-{asset_id}",
            "kind": "rest",
            "state": state,
            "contract": {"input": {}, "output": {}, "errors": {}, "sla": {}},
            "version": 1,
            "owner_role": "",
            "endpoint": "/x",
            "method": "POST",
            "a2a_exposed": False,
            "last_seen_at": None,
            "updated_at": None,
        }
    )


def _seed_listing(
    db: FakeDB,
    *,
    asset_id: str,
    unpublished_at: str | None = None,
    tenant_id: str = TENANT,
) -> None:
    db["portal_listings"].docs.append(
        {
            "tenant_id": tenant_id,
            "asset_type": "capability_asset",
            "asset_key": asset_id,
            "unpublished_at": unpublished_at,
        }
    )


def _build_app(*, override_auth: bool = True) -> FastAPI:
    app = FastAPI()
    app.include_router(capability_assets.admin_router)
    if override_auth:
        app.dependency_overrides[get_current_admin_user] = lambda: {
            "username": "admin",
            "user_id": "admin",
            "tenant_id": TENANT,
            "role_name": "组织管理员",
            "permission_codes": [],
        }
    return app


@pytest.fixture()
def db(monkeypatch) -> FakeDB:
    fake = FakeDB()
    _seed_asset(fake, asset_id="cap-active", state="active")
    _seed_asset(fake, asset_id="cap-offline", state="offline")
    _seed_asset(fake, asset_id="cap-listed", state="offline")
    _seed_asset(fake, asset_id="cap-other-tenant", state="offline", tenant_id="other-tenant")
    _seed_listing(fake, asset_id="cap-listed")
    monkeypatch.setattr(capability_assets, "get_db", lambda: fake)
    return fake


@pytest.fixture()
def api(db: FakeDB) -> TestClient:
    return TestClient(_build_app())


def test_delete_requires_auth() -> None:
    client = TestClient(_build_app(override_auth=False))
    assert client.delete("/capabilities/cap-offline").status_code == 401


def test_delete_unknown_asset_returns_404(api: TestClient) -> None:
    response = api.delete("/capabilities/cap-missing")
    assert response.status_code == 404
    assert response.json()["detail"] == "capability_not_found"


def test_delete_cross_tenant_returns_404(api: TestClient) -> None:
    """跨租户不可见：他租户资产按不存在处理，不能静默成功。"""
    response = api.delete("/capabilities/cap-other-tenant")
    assert response.status_code == 404
    assert response.json()["detail"] == "capability_not_found"


def test_delete_active_asset_returns_409(api: TestClient) -> None:
    response = api.delete("/capabilities/cap-active")
    assert response.status_code == 409
    assert response.json()["detail"] == "capability_active_cannot_delete"


def test_delete_listed_asset_returns_409(api: TestClient) -> None:
    response = api.delete("/capabilities/cap-listed")
    assert response.status_code == 409
    assert response.json()["detail"] == "capability_listed_cannot_delete"


def test_delete_offline_asset_succeeds(api: TestClient, db: FakeDB) -> None:
    response = api.delete("/capabilities/cap-offline")
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    assert body["message"] == "deleted"
    assert body["data"]["asset_id"] == "cap-offline"
    remaining = {doc["asset_id"] for doc in db["capability_assets"].docs}
    assert "cap-offline" not in remaining
    # 审计 best-effort 写入：成功路径必须留下 capability.delete 记录
    audits = [doc for doc in db["position_role_audit_logs"].docs if doc.get("action") == "capability.delete"]
    assert len(audits) == 1
    assert audits[0]["target_id"] == "cap-offline"


def test_delete_twice_returns_404(api: TestClient) -> None:
    assert api.delete("/capabilities/cap-offline").status_code == 200
    assert api.delete("/capabilities/cap-offline").status_code == 404
