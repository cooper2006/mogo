"""045 FR-6: role guard for ``PATCH /api/v1/capabilities/{asset_id}`` -> ``offline``.

Regression background: the guard used to read ``current_user["role"]`` while
``get_current_admin_user`` only resolves ``role_name`` (defaulting to the
"组织管理员" role name), so the branch rejected every account with 403 --
including the tenant administrator. 2026-12-11 fixed it to read ``role_name``;
the allowed set matches ``registry.OFFLINE_APPROVER_ROLES`` and the role-name
sets used by trust_ratings / memories / portal_admin (a tenant administrator is
the highest administrator inside a tenant).

Coverage: a tenant administrator may take an asset offline, a plain member gets
403, and non-offline edits are not blocked by this guard.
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


class FakeCollection:
    def __init__(self, name: str) -> None:
        self.name = name
        self.docs: list[dict] = []

    async def find_one(self, filt: dict) -> dict | None:
        for doc in self.docs:
            if _matches(doc, filt):
                return dict(doc)
        return None

    async def replace_one(self, filt: dict, doc: dict) -> SimpleNamespace:
        for index, existing in enumerate(self.docs):
            if _matches(existing, filt):
                self.docs[index] = dict(doc)
                return SimpleNamespace(matched_count=1, modified_count=1)
        return SimpleNamespace(matched_count=0, modified_count=0)

    async def insert_one(self, doc: dict) -> SimpleNamespace:
        self.docs.append(dict(doc))
        return SimpleNamespace(inserted_id=doc.get("_id"))


class FakeDB:
    def __init__(self) -> None:
        self._collections: dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        return self._collections.setdefault(name, FakeCollection(name))


def _seed_asset(db: FakeDB, *, asset_id: str = "cap-state", state: str = "active") -> None:
    db["capability_assets"].docs.append(
        {
            "asset_id": asset_id,
            "tenant_id": TENANT,
            "name": f"资产-{asset_id}",
            "kind": "rest",
            "state": state,
            "contract": {"input": {}, "output": {}, "errors": {}, "sla": {}},
            "version": 1,
            "owner_role": "",
            "endpoint": "/x",
            "method": "POST",
            "a2a_exposed": False,
            "versions": [],
        }
    )


def _build_app(role_name: str) -> FastAPI:
    app = FastAPI()
    app.include_router(capability_assets.admin_router)
    app.dependency_overrides[get_current_admin_user] = lambda: {
        "username": "admin",
        "user_id": "admin",
        "tenant_id": TENANT,
        "role_name": role_name,
        "permission_codes": [],
    }
    return app


@pytest.fixture()
def db(monkeypatch) -> FakeDB:
    fake = FakeDB()
    _seed_asset(fake)
    monkeypatch.setattr(capability_assets, "get_db", lambda: fake)
    return fake


def test_tenant_admin_can_take_asset_offline(db: FakeDB) -> None:
    client = TestClient(_build_app("租户管理员"))
    response = client.patch("/capabilities/cap-state", json={"state": "offline"})
    assert response.status_code == 200
    assert response.json()["data"]["state"] == "offline"
    assert db["capability_assets"].docs[0]["state"] == "offline"


def test_full_access_admin_can_take_asset_offline(db: FakeDB) -> None:
    client = TestClient(_build_app("full_access_admin"))
    response = client.patch("/capabilities/cap-state", json={"state": "offline"})
    assert response.status_code == 200


def test_member_cannot_take_asset_offline(db: FakeDB) -> None:
    client = TestClient(_build_app("普通成员"))
    response = client.patch("/capabilities/cap-state", json={"state": "offline"})
    assert response.status_code == 403
    assert response.json()["detail"] == "offline requires tenant administrator role"
    assert db["capability_assets"].docs[0]["state"] == "active"


def test_member_can_edit_without_state_change(db: FakeDB) -> None:
    """The offline guard only blocks the offline transition; renaming still works."""
    client = TestClient(_build_app("普通成员"))
    response = client.patch("/capabilities/cap-state", json={"name": "改名后"})
    assert response.status_code == 200
    assert response.json()["data"]["name"] == "改名后"
