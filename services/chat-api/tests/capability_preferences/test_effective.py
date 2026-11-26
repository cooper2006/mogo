"""066 生效侧：默认值回落、工具减法、本体求交与 turn 级取数（FR-009 ~ FR-021）。"""

from __future__ import annotations

import pytest

from app.capability_preferences import effective
from app.capability_preferences.document import parse_document
from app.capability_preferences.turn_defaults import (
    resolve_default_employee,
    resolve_default_model,
    turn_capability_document,
)

P1 = "p1"
MODEL = "m1"


class MemoryPreferences:
    def __init__(self, payload=None, error: Exception | None = None) -> None:
        self.payload = payload
        self.error = error

    async def load_raw(self, tenant_id, user_id):
        if self.error is not None:
            raise self.error
        return self.payload

    async def load(self, tenant_id, user_id):
        return parse_document((self.payload or {}).get("preferences"))


def test_empty_document_yields_no_override():
    document = parse_document(None)
    assert effective.default_model_instance_id(document) is None
    assert effective.default_employee_id(document) is None
    assert effective.knowledge_defaults(document) == {"base_ids": (), "qa_enabled": None}
    assert effective.memory_scopes(document) is None
    assert effective.auto_sediment(document) is None
    assert effective.disabled_tool_ids(document) is None


def test_document_values_are_projected():
    document = parse_document(
        {
            "model": {"model_instance_id": MODEL},
            "employee": {"employee_id": "e1"},
            "knowledge": {"base_ids": ["k1", "k2"], "qa_enabled": True},
            "tools": {"disabled": ["t1"]},
            "memory": {"scopes": ["personal"], "auto_sediment": False},
        }
    )
    assert effective.default_model_instance_id(document) == MODEL
    assert effective.default_employee_id(document) == "e1"
    assert effective.knowledge_defaults(document) == {"base_ids": ("k1", "k2"), "qa_enabled": True}
    assert effective.disabled_tool_ids(document) == ("t1",)
    assert effective.memory_scopes(document) == ("personal",)
    assert effective.auto_sediment(document) is False


# ── 本体求交（FR-019 / FR-020） ─────────────────────────────────────────


def test_unset_ontology_selection_means_no_filter():
    document = parse_document({})
    assert effective.effective_ontology_ids(document, frozenset({"o1"})) is None


def test_selected_ontology_is_intersected_with_visibility():
    document = parse_document({"ontology": {"scope": "selected", "ids": ["o1", "o2"]}})
    assert effective.effective_ontology_ids(document, frozenset({"o1"})) == frozenset({"o1"})
    # 授权全部撤销 → 空集合（fail-closed，选择记录本身不删除）
    assert effective.effective_ontology_ids(document, frozenset()) == frozenset()


def test_ontology_intersection_restores_when_permission_returns():
    document = parse_document({"ontology": {"scope": "selected", "ids": ["o1", "o2"]}})
    assert effective.effective_ontology_ids(document, frozenset({"o2"})) == frozenset({"o2"})
    assert effective.effective_ontology_ids(document, frozenset({"o1", "o2"})) == frozenset({"o1", "o2"})


def test_ontology_visibility_unknown_keeps_caller_semantics():
    document = parse_document({"ontology": {"scope": "selected", "ids": ["o1"]}})
    assert effective.effective_ontology_ids(document, None) is None


# ── 异步读取器：失败一律降级 ───────────────────────────────────────────


@pytest.mark.asyncio
async def test_disabled_tools_reads_store_and_degrades_on_error():
    ok = MemoryPreferences({"version": 1, "preferences": {"tools": {"disabled": ["t1"]}}})
    assert await effective.disabled_tools("t1", "u1", store=ok) == ("t1",)

    broken = MemoryPreferences(error=RuntimeError("db down"))
    assert await effective.disabled_tools("t1", "u1", store=broken) is None


@pytest.mark.asyncio
async def test_ontology_filter_skips_visibility_lookup_without_selection():
    calls: list[tuple] = []

    async def visible(tenant_id, user_id):
        calls.append((tenant_id, user_id))
        return ("o1",)

    store = MemoryPreferences({"version": 1, "preferences": {}})
    assert await effective.ontology_filter("t1", "u1", store=store, visible_provider=visible) is None
    assert calls == [], "未选择子集时不应触发可见性查询"

    selected = MemoryPreferences(
        {"version": 1, "preferences": {"ontology": {"scope": "selected", "ids": ["o1", "o2"]}}}
    )
    assert await effective.ontology_filter(
        "t1", "u1", store=selected, visible_provider=visible
    ) == frozenset({"o1"})
    assert calls == [("t1", "u1")]


# ── turn 级取数（FR-004 / FR-005 / FR-009） ────────────────────────────


@pytest.mark.asyncio
async def test_turn_document_prefers_session_baseline():
    session_row = {"capability_baseline": {"preferences": {"model": {"model_instance_id": "m9"}}}}
    store = MemoryPreferences({"version": 1, "preferences": {"model": {"model_instance_id": "m1"}}})
    document = await turn_capability_document(
        tenant_id="t1", user_id="u1", session_row=session_row, store=store
    )
    assert effective.default_model_instance_id(document) == "m9"


@pytest.mark.asyncio
async def test_turn_document_falls_back_to_preferences():
    store = MemoryPreferences({"version": 2, "preferences": {"model": {"model_instance_id": "m2"}}})
    document = await turn_capability_document(
        tenant_id="t1", user_id="u1", session_row={"project_id": "p"}, store=store
    )
    assert effective.default_model_instance_id(document) == "m2"


@pytest.mark.asyncio
async def test_turn_document_degrades_to_empty():
    store = MemoryPreferences(error=RuntimeError("db down"))
    document = await turn_capability_document(tenant_id="t1", user_id="u1", store=store)
    assert effective.default_model_instance_id(document) is None


@pytest.mark.asyncio
async def test_default_model_requires_a_resolvable_model():
    document = parse_document({"model": {"model_instance_id": MODEL}})

    async def ok_resolver(tenant_id, model_instance_id):
        return {"_id": model_instance_id}

    async def gone_resolver(tenant_id, model_instance_id):
        raise ValueError("model unavailable")

    assert await resolve_default_model("t1", document, resolver=ok_resolver) == MODEL
    assert await resolve_default_model("t1", document, resolver=gone_resolver) is None
    assert await resolve_default_model("t1", parse_document(None), resolver=ok_resolver) is None


@pytest.mark.asyncio
async def test_default_employee_skips_unbindable_employee():
    document = parse_document({"employee": {"employee_id": "e1"}})

    async def ok_resolver(*, tenant_id, user_id, employee_id):
        return {"employee_id": employee_id}

    async def denied_resolver(*, tenant_id, user_id, employee_id):
        raise RuntimeError("employee archived")

    assert await resolve_default_employee("t1", "u1", document, resolver=ok_resolver) == {"employee_id": "e1"}
    assert await resolve_default_employee("t1", "u1", document, resolver=denied_resolver) is None
    assert await resolve_default_employee("t1", "u1", parse_document(None), resolver=ok_resolver) is None
