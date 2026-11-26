"""066 端点：GET/PUT、版本乐观锁、422/409 口径与幂等。"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.endpoints import capability_preferences as endpoint
from app.api.principal import ApiPrincipal, require_end_user_principal
from app.capability_preferences.document import dump_preferences, parse_document
from app.capability_preferences.store import PreferenceConflict
from app.capability_preferences.validation import PreferenceValidator


class Identity:
    visible_project_keys = frozenset()
    visible_department_ids = frozenset()


class MemoryStore:
    """内存版偏好存储：实现与真实 store 相同的读写契约。"""

    def __init__(self) -> None:
        self.raw: dict | None = None

    async def load_raw(self, tenant_id: str, user_id: str):
        return self.raw

    async def load(self, tenant_id: str, user_id: str):
        return parse_document((self.raw or {}).get("preferences") or {})

    async def save(self, *, tenant_id, user_id, document, expected_version: int = 0):
        current = int((self.raw or {}).get("version") or 0)
        if expected_version != current:
            raise PreferenceConflict(current)
        self.raw = {"version": current + 1, "preferences": dump_preferences(document)}
        return document


def _validator(*, runtime_mode: str = "on_demand") -> PreferenceValidator:
    async def plugin_ids(tenant_id, user_id):
        return ["p1", "p2"]

    async def ontology_ids(tenant_id, user_id):
        return ["o1"]

    async def memory_identity(tenant_id, user_id):
        return Identity()

    async def mode_probe():
        return runtime_mode

    async def employee_probe(tenant_id, user_id, employee_id):
        raise ValueError("archived")

    async def model_probe(tenant_id, model_instance_id):
        return {}

    return PreferenceValidator(
        plugin_ids_provider=plugin_ids,
        ontology_ids_provider=ontology_ids,
        memory_identity_provider=memory_identity,
        runtime_mode_probe=mode_probe,
        employee_probe=employee_probe,
        model_probe=model_probe,
    )


@pytest.fixture()
def client(monkeypatch):
    store = MemoryStore()
    monkeypatch.setattr(endpoint, "store", store)
    monkeypatch.setattr(endpoint, "validator", _validator())
    app = FastAPI()
    app.include_router(endpoint.router, prefix="/api/v1")
    app.dependency_overrides[require_end_user_principal] = lambda: ApiPrincipal(
        kind="end_user", tenant_id="t1", user_id="u1",
    )
    with TestClient(app) as test_client:
        yield test_client, store


def test_get_returns_empty_preferences_and_catalog(client):
    test_client, _ = client
    response = test_client.get("/api/v1/me/capability-preferences")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["version"] == 0
    assert data["preferences"]["plugins"] == {"enabled": [], "modes": {}}
    assert data["invalid"] == {}
    assert data["runtimeMode"] == "on_demand"
    assert data["catalog"]["plugins"] == ["p1", "p2"]
    assert data["catalog"]["memoryScopes"] == ["personal"]


def test_put_persists_and_bumps_the_version(client):
    test_client, store = client
    payload = {"version": 0, "preferences": {"plugins": {"enabled": ["p1"]}}}
    response = test_client.put("/api/v1/me/capability-preferences", json=payload)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["version"] == 1
    assert data["preferences"]["plugins"] == {"enabled": ["p1"], "modes": {}}
    assert store.raw["version"] == 1


def test_put_is_idempotent_for_the_same_payload(client):
    test_client, _ = client
    payload = {"version": 0, "preferences": {"memory": {"scopes": ["personal"]}}}
    first = test_client.put("/api/v1/me/capability-preferences", json=payload).json()["data"]
    second = test_client.put(
        "/api/v1/me/capability-preferences",
        json={"version": 1, "preferences": payload["preferences"]},
    ).json()["data"]
    assert first["preferences"] == second["preferences"]
    assert (first["version"], second["version"]) == (1, 2)


def test_stale_version_returns_409_with_current_version(client):
    test_client, _ = client
    test_client.put(
        "/api/v1/me/capability-preferences",
        json={"version": 0, "preferences": {"plugins": {"enabled": ["p1"]}}},
    )
    response = test_client.put(
        "/api/v1/me/capability-preferences",
        json={"version": 0, "preferences": {"plugins": {"enabled": ["p2"]}}},
    )
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "preference_version_conflict"
    assert detail["currentVersion"] == 1


def test_tool_enablement_is_rejected(client):
    test_client, store = client
    response = test_client.put(
        "/api/v1/me/capability-preferences",
        json={"version": 0, "preferences": {"tools": {"enabled": ["shell"]}}},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "tool_enable_forbidden"
    assert store.raw is None


def test_invisible_plugin_is_rejected(client):
    test_client, store = client
    response = test_client.put(
        "/api/v1/me/capability-preferences",
        json={"version": 0, "preferences": {"plugins": {"enabled": ["p9"]}}},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "plugin_unavailable"
    assert store.raw is None


def test_deferred_is_rejected_when_runtime_is_off(client, monkeypatch):
    test_client, store = client
    monkeypatch.setattr(endpoint, "validator", _validator(runtime_mode="off"))
    response = test_client.put(
        "/api/v1/me/capability-preferences",
        json={"version": 0, "preferences": {"plugins": {"enabled": ["p1"], "modes": {"p1": "deferred"}}}},
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "plugin_mode_requires_on_demand"
    assert detail["details"]["runtimeMode"] == "off"
    assert store.raw is None


def test_get_marks_stale_employee_without_failing(client):
    test_client, store = client
    store.raw = {
        "version": 3,
        "preferences": {"employee": {"employeeId": "e9"}, "plugins": {"enabled": ["p9"]}},
    }
    response = test_client.get("/api/v1/me/capability-preferences")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["version"] == 3
    assert data["invalid"] == {"employee": ["e9"], "plugins": ["p9"]}
    assert data["preferences"]["employee"]["employeeId"] == "e9"
