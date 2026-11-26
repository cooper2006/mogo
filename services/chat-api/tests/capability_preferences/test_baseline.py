"""066 会话基线：物化、读取、覆盖与撤回、端点口径（FR-005 ~ FR-008 / FR-027）。"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.endpoints import capability_baseline as endpoint
from app.api.principal import ApiPrincipal, require_end_user_principal
from app.capability_preferences import baseline as baseline_module
from app.capability_preferences.baseline import (
    BASELINE_FIELD,
    BASELINE_HISTORY_LIMIT,
    SessionCapabilityBaselineStore,
    SessionNotFound,
    baseline_document,
    baseline_payload,
)
from app.capability_preferences.document import dump_preferences, parse_document
from app.capability_preferences.store import PreferenceConflict
from app.capability_preferences.validation import PreferenceValidator


class UpdateResult:
    def __init__(self, matched_count: int) -> None:
        self.matched_count = matched_count


class FakeSessions:
    """只实现基线读写用到的两个动作，行为对齐 Mongo 语义。"""

    def __init__(self) -> None:
        self.docs: dict[str, dict] = {}

    @staticmethod
    def _matches(doc: dict, filters: dict) -> bool:
        for key, value in filters.items():
            if key == "$and":
                if not all(FakeSessions._matches(doc, part) for part in value):
                    return False
                continue
            if key == "$or":
                if not any(FakeSessions._matches(doc, part) for part in value):
                    return False
                continue
            if isinstance(value, dict) and "$exists" in value:
                if bool(key in doc) != bool(value["$exists"]):
                    return False
                continue
            if doc.get(key) != value:
                return False
        return True

    async def find_one(self, filters: dict, projection: dict | None = None):
        for doc in self.docs.values():
            if self._matches(doc, filters):
                return dict(doc)
        return None

    async def update_one(self, filters: dict, update: dict):
        for doc in self.docs.values():
            if self._matches(doc, filters):
                doc.update(update["$set"])
                return UpdateResult(1)
        return UpdateResult(0)


class FakeDB:
    def __init__(self) -> None:
        self.sessions = FakeSessions()

    def __getitem__(self, name: str):
        assert name == baseline_module.SESSIONS_COLLECTION
        return self.sessions


class MemoryPreferences:
    """内存版偏好存储（与真实 store 相同的读写契约）。"""

    def __init__(self) -> None:
        self.raw: dict | None = None

    async def load_raw(self, tenant_id: str, user_id: str):
        return self.raw

    async def load(self, tenant_id: str, user_id: str):
        return parse_document((self.raw or {}).get("preferences"))

    async def save(self, *, tenant_id, user_id, document, expected_version: int = 0):
        current = int((self.raw or {}).get("version") or 0)
        if expected_version != current:
            raise PreferenceConflict(current)
        self.raw = {"version": current + 1, "preferences": dump_preferences(document)}
        return document


class Identity:
    visible_project_keys = frozenset()
    visible_department_ids = frozenset()


def _validator(*, runtime_mode: str = "on_demand") -> PreferenceValidator:
    async def plugin_ids(tenant_id, user_id):
        return ["p1"]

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
def db(monkeypatch):
    fake = FakeDB()
    monkeypatch.setattr(baseline_module, "get_db", lambda: fake)
    return fake


@pytest.fixture()
def prefs():
    return MemoryPreferences()


@pytest.fixture()
def store(db, prefs):
    return SessionCapabilityBaselineStore(preference_store=prefs)


def _seed_session(db: FakeDB, *, session_id="s1", tenant_id="t1", user_id="u1", **extra) -> dict:
    doc = {"_id": session_id, "tenant_id": tenant_id, "user_id": user_id, **extra}
    db.sessions.docs[session_id] = doc
    return doc


# ── 物化（FR-005 / FR-007：只在缺失时写，偏好不回溯） ──────────────────────


@pytest.mark.asyncio
async def test_materialize_copies_current_preferences_once(db, prefs, store):
    _seed_session(db)
    prefs.raw = {"version": 4, "preferences": {"plugins": {"enabled": ["p1"], "modes": {}}}}
    baseline = await store.materialize(tenant_id="t1", user_id="u1", session_id="s1")
    assert baseline["source_version"] == 4
    assert baseline["preferences"]["plugins"]["enabled"] == ["p1"]
    assert db.sessions.docs["s1"][BASELINE_FIELD]["source_version"] == 4

    prefs.raw = {"version": 5, "preferences": {"plugins": {"enabled": [], "modes": {}}}}
    again = await store.materialize(tenant_id="t1", user_id="u1", session_id="s1")
    assert again["source_version"] == 4, "偏好更新不得回溯已物化基线"


@pytest.mark.asyncio
async def test_materialize_ignores_unknown_or_foreign_session(db, prefs, store):
    _seed_session(db, session_id="other", user_id="u2")
    prefs.raw = {"version": 1, "preferences": {}}
    assert await store.materialize(tenant_id="t1", user_id="u1", session_id="other") is None
    assert await store.materialize(tenant_id="t1", user_id="u1", session_id="missing") is None
    assert BASELINE_FIELD not in db.sessions.docs["other"]


@pytest.mark.asyncio
async def test_materialize_write_failure_degrades(db, prefs, store, monkeypatch):
    _seed_session(db)
    prefs.raw = {"version": 1, "preferences": {}}

    async def boom(filters, update):
        raise RuntimeError("db down")

    monkeypatch.setattr(db.sessions, "update_one", boom)
    assert await store.materialize(tenant_id="t1", user_id="u1", session_id="s1") is None


# ── 读取 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_read_reports_missing_baseline_without_writing(db, prefs, store):
    _seed_session(db)
    prefs.raw = {"version": 7, "preferences": {"plugins": {"enabled": ["p1"], "modes": {}}}}
    data = await store.read(tenant_id="t1", user_id="u1", session_id="s1")
    assert data["exists"] is False
    assert data["preference_version"] == 7
    assert BASELINE_FIELD not in db.sessions.docs["s1"]
    assert data["preferences"] == dump_preferences(parse_document(None))


@pytest.mark.asyncio
async def test_read_foreign_session_returns_empty(db, prefs, store):
    _seed_session(db, session_id="other", user_id="u2")
    prefs.raw = {"version": 2, "preferences": {}}
    data = await store.read(tenant_id="t1", user_id="u1", session_id="other")
    assert data["exists"] is False


@pytest.mark.asyncio
async def test_read_tolerates_corrupt_baseline(db, prefs, store):
    _seed_session(db, **{BASELINE_FIELD: {"preferences": "not-a-dict"}})
    data = await store.read(tenant_id="t1", user_id="u1", session_id="s1")
    assert data["exists"] is True
    assert data["preferences"] == dump_preferences(parse_document(None))
    assert baseline_document(db.sessions.docs["s1"]).plugins.enabled == []


# ── 覆盖与撤回（FR-006 / FR-007） ───────────────────────────────────────


@pytest.mark.asyncio
async def test_replace_keeps_previous_baseline_for_rollback(db, prefs, store):
    _seed_session(db)
    prefs.raw = {"version": 1, "preferences": {"plugins": {"enabled": ["p1"], "modes": {}}}}
    await store.materialize(tenant_id="t1", user_id="u1", session_id="s1")

    replacement = parse_document({"model": {"model_instance_id": "m9"}})
    updated = await store.replace(
        tenant_id="t1", user_id="u1", session_id="s1", document=replacement, source_version=1
    )
    assert updated["preferences"]["model"]["modelInstanceId"] == "m9"
    assert len(updated["history"]) == 1
    assert updated["history"][0]["preferences"]["plugins"]["enabled"] == ["p1"]

    restored = await store.rollback(tenant_id="t1", user_id="u1", session_id="s1")
    assert baseline_payload(db.sessions.docs["s1"])["preferences"]["plugins"]["enabled"] == ["p1"]
    assert restored["history"] == []


@pytest.mark.asyncio
async def test_history_is_bounded(db, prefs, store):
    _seed_session(db)
    prefs.raw = {"version": 1, "preferences": {}}
    await store.materialize(tenant_id="t1", user_id="u1", session_id="s1")
    for index in range(BASELINE_HISTORY_LIMIT + 3):
        await store.replace(
            tenant_id="t1",
            user_id="u1",
            session_id="s1",
            document=parse_document({"model": {"model_instance_id": f"m{index}"}}),
        )
    raw = baseline_payload(db.sessions.docs["s1"])
    assert len(raw["history"]) == BASELINE_HISTORY_LIMIT


@pytest.mark.asyncio
async def test_replace_and_rollback_reject_unknown_session(db, prefs, store):
    with pytest.raises(SessionNotFound):
        await store.replace(
            tenant_id="t1", user_id="u1", session_id="missing",
            document=parse_document(None),
        )
    with pytest.raises(SessionNotFound):
        await store.rollback(tenant_id="t1", user_id="u1", session_id="missing")


@pytest.mark.asyncio
async def test_rollback_without_history_is_noop(db, prefs, store):
    _seed_session(db)
    prefs.raw = {"version": 1, "preferences": {}}
    await store.materialize(tenant_id="t1", user_id="u1", session_id="s1")
    before = baseline_payload(db.sessions.docs["s1"])
    after = await store.rollback(tenant_id="t1", user_id="u1", session_id="s1")
    assert after["preferences"] == before["preferences"]


# ── 端点（FR-027 / FR-030） ─────────────────────────────────────────────


@pytest.fixture()
def client(db, prefs, monkeypatch):
    monkeypatch.setattr(endpoint, "baseline_store", SessionCapabilityBaselineStore(preference_store=prefs))
    monkeypatch.setattr(endpoint, "preference_store", prefs)
    monkeypatch.setattr(endpoint, "validator", _validator())
    app = FastAPI()
    app.include_router(endpoint.router, prefix="/api/v1")
    app.dependency_overrides[require_end_user_principal] = lambda: ApiPrincipal(
        kind="end_user", tenant_id="t1", user_id="u1",
    )
    with TestClient(app) as test_client:
        yield test_client


def test_get_baseline_prefills_and_reports_versions(client, db, prefs):
    _seed_session(db)
    prefs.raw = {"version": 3, "preferences": {"plugins": {"enabled": ["p1"], "modes": {}}}}
    response = client.get("/api/v1/sessions/s1/capability-baseline")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["exists"] is False
    assert data["preferenceVersion"] == 3
    assert data["preferenceUpdated"] is False
    assert data["catalog"]["plugins"] == ["p1"]


def test_put_baseline_replaces_and_flags_stale_preferences(client, db, prefs):
    _seed_session(db)
    prefs.raw = {"version": 1, "preferences": {}}
    client.get("/api/v1/sessions/s1/capability-baseline")
    response = client.put(
        "/api/v1/sessions/s1/capability-baseline",
        json={"preferences": {"model": {"model_instance_id": "m1"}}},
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["exists"] is True
    assert payload["preferences"]["model"]["modelInstanceId"] == "m1"
    assert payload["sourceVersion"] == 1

    prefs.raw = {"version": 2, "preferences": {}}
    later = client.get("/api/v1/sessions/s1/capability-baseline").json()["data"]
    assert later["preferenceVersion"] == 2
    assert later["preferenceUpdated"] is True
    assert later["canRollback"] is False, "首次覆盖没有旧基线可撤回"

    client.put(
        "/api/v1/sessions/s1/capability-baseline",
        json={"preferences": {"model": {"model_instance_id": "m2"}}},
    )
    rolled = client.get("/api/v1/sessions/s1/capability-baseline").json()["data"]
    assert rolled["canRollback"] is True


def test_put_baseline_rejects_tool_enablement(client, db, prefs):
    _seed_session(db)
    prefs.raw = {"version": 1, "preferences": {}}
    response = client.put(
        "/api/v1/sessions/s1/capability-baseline",
        json={"preferences": {"tools": {"disabled": [], "enabled": ["t1"]}}},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "tool_enable_forbidden"


def test_put_baseline_unknown_session_is_404(client, db, prefs):
    prefs.raw = {"version": 1, "preferences": {}}
    response = client.put(
        "/api/v1/sessions/ghost/capability-baseline", json={"preferences": {}}
    )
    assert response.status_code == 404


def test_rollback_endpoint_restores_previous(client, db, prefs):
    _seed_session(db)
    prefs.raw = {"version": 1, "preferences": {"plugins": {"enabled": ["p1"], "modes": {}}}}
    client.post("/api/v1/sessions/s1/capability-baseline/from-preferences")
    client.put(
        "/api/v1/sessions/s1/capability-baseline",
        json={"preferences": {"model": {"model_instance_id": "m2"}}},
    )
    response = client.post("/api/v1/sessions/s1/capability-baseline/rollback")
    assert response.status_code == 200
    assert response.json()["data"]["preferences"]["plugins"]["enabled"] == ["p1"]


def test_from_preferences_is_explicit(client, db, prefs):
    _seed_session(db)
    prefs.raw = {"version": 5, "preferences": {"model": {"model_instance_id": "m5"}}}
    response = client.post("/api/v1/sessions/s1/capability-baseline/from-preferences")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["sourceVersion"] == 5
    assert data["preferenceUpdated"] is False
    assert data["preferences"]["model"]["modelInstanceId"] == "m5"


def test_promote_requires_baseline(client, db, prefs):
    _seed_session(db)
    prefs.raw = {"version": 1, "preferences": {}}
    response = client.post("/api/v1/sessions/s1/capability-baseline/promote")
    assert response.status_code == 404


def test_promote_writes_preferences_with_version_lock(client, db, prefs):
    _seed_session(db)
    prefs.raw = {"version": 1, "preferences": {}}
    client.put(
        "/api/v1/sessions/s1/capability-baseline",
        json={"preferences": {"model": {"model_instance_id": "m8"}}},
    )
    response = client.post("/api/v1/sessions/s1/capability-baseline/promote")
    assert response.status_code == 200
    assert response.json()["data"]["version"] == 2
    assert prefs.raw["preferences"]["model"]["modelInstanceId"] == "m8"
