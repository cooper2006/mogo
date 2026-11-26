"""066 写入校验与能力目录：越权、模式一致性、失效标记。"""

from __future__ import annotations

import asyncio

import pytest

from app.capability_preferences.document import parse_document
from app.capability_preferences.validation import (
    CapabilityCatalog,
    PreferenceValidationError,
    PreferenceValidator,
)


class Identity:
    def __init__(self, *, projects=frozenset(), departments=frozenset()) -> None:
        self.visible_project_keys = projects
        self.visible_department_ids = departments


class Probe:
    """可编排的探测桩：记录调用次数，按需抛错。"""

    def __init__(self, *, result=None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[tuple] = []

    async def __call__(self, *args):
        self.calls.append(args)
        if self.error is not None:
            raise self.error
        return self.result


def _validator(
    *,
    plugins=("p1", "p2"),
    ontologies=("o1",),
    identity: Identity | None = None,
    runtime_mode: str = "off",
    employee=None,
    model=None,
) -> PreferenceValidator:
    async def plugin_ids(tenant_id, user_id):
        return list(plugins)

    async def ontology_ids(tenant_id, user_id):
        return list(ontologies)

    async def memory_identity(tenant_id, user_id):
        return identity or Identity()

    async def mode_probe():
        return runtime_mode

    return PreferenceValidator(
        plugin_ids_provider=plugin_ids,
        ontology_ids_provider=ontology_ids,
        memory_identity_provider=memory_identity,
        runtime_mode_probe=mode_probe,
        employee_probe=employee or Probe(),
        model_probe=model or Probe(),
    )


def _validate(validator: PreferenceValidator, raw: dict, *, user_id: str = "u1") -> CapabilityCatalog:
    return asyncio.run(
        validator.validate(tenant_id="t1", user_id=user_id, document=parse_document(raw)),
    )


def _code(validator: PreferenceValidator, raw: dict) -> str:
    with pytest.raises(PreferenceValidationError) as rejected:
        _validate(validator, raw)
    return rejected.value.code


def test_visible_preferences_pass_and_return_catalog():
    validator = _validator(identity=Identity(projects=frozenset({("t1", "p1")})))
    catalog = _validate(
        validator,
        {
            "plugins": {"enabled": ["p1", "p2"], "modes": {"p2": "eager"}},
            "memory": {"scopes": ["personal", "project"]},
            "ontology": {"scope": "selected", "ids": ["o1"]},
        },
    )
    assert catalog.plugins == ("p1", "p2")
    assert catalog.ontologies == frozenset({"o1"})
    assert catalog.memory_scopes == ("personal", "project")


def test_invisible_plugin_is_rejected():
    assert _code(_validator(), {"plugins": {"enabled": ["p9"]}}) == "plugin_unavailable"
    assert _code(_validator(), {"plugins": {"modes": {"p9": "deferred"}}}) == "plugin_unavailable"


def test_deferred_requires_on_demand_runtime():
    raw = {"plugins": {"enabled": ["p1"], "modes": {"p1": "deferred"}}}
    assert _code(_validator(runtime_mode="off"), raw) == "plugin_mode_requires_on_demand"
    assert _code(_validator(runtime_mode="forced"), raw) == "plugin_mode_requires_on_demand"
    catalog = _validate(_validator(runtime_mode="on_demand"), raw)
    assert catalog.runtime_mode == "on_demand"


def test_eager_modes_stay_writable_when_runtime_is_off():
    catalog = _validate(_validator(runtime_mode="off"), {"plugins": {"enabled": ["p1"]}})
    assert catalog.runtime_mode == "off"


def test_memory_scope_requires_identity():
    assert _code(_validator(), {"memory": {"scopes": ["project"]}}) == "memory_scope_forbidden"
    assert _code(
        _validator(identity=Identity(projects=frozenset({("t1", "p1")}))),
        {"memory": {"scopes": ["department"]}},
    ) == "memory_scope_forbidden"


def test_ontology_subset_is_enforced():
    assert _code(
        _validator(), {"ontology": {"scope": "selected", "ids": ["o9"]}},
    ) == "ontology_not_visible"
    assert _code(
        _validator(ontologies=()), {"ontology": {"scope": "selected", "ids": ["o1"]}},
    ) == "ontology_not_visible"


def test_employee_and_model_must_be_usable():
    assert _code(_validator(employee=Probe(error=ValueError("archived"))), {"employee": {"employeeId": "e9"}}) == "employee_unavailable"
    assert _code(_validator(model=Probe(error=ValueError("gone"))), {"model": {"modelInstanceId": "m9"}}) == "model_unavailable"
    _validate(_validator(employee=Probe(result={}), model=Probe(result={})), {
        "employee": {"employeeId": "e1"}, "model": {"modelInstanceId": "m1"},
    })


def test_missing_identity_is_rejected():
    with pytest.raises(PreferenceValidationError) as rejected:
        asyncio.run(_validator().validate(tenant_id="", user_id="u1", document=parse_document({})))
    assert rejected.value.code == "identity_required"


def test_catalog_failure_blocks_writes_but_degrades_reads():
    async def broken(tenant_id, user_id):
        raise RuntimeError("mongo down")

    validator = PreferenceValidator(
        plugin_ids_provider=broken,
        ontology_ids_provider=broken,
        memory_identity_provider=broken,
        runtime_mode_probe=broken,
    )
    with pytest.raises(PreferenceValidationError) as rejected:
        asyncio.run(validator.validate(tenant_id="t1", user_id="u1", document=parse_document({})))
    assert rejected.value.code == "plugin_catalog_unavailable"

    catalog = asyncio.run(validator.catalog("t1", "u1", tolerant=True))
    assert catalog.plugins == ()
    assert catalog.memory_scopes == ("personal",)
    assert catalog.runtime_mode == "off"


def test_stale_references_mark_without_failing():
    validator = _validator(
        identity=Identity(projects=frozenset({("t1", "p1")})),
        employee=Probe(error=ValueError("archived")),
        model=Probe(error=ValueError("gone")),
    )
    document = parse_document({
        "plugins": {"enabled": ["p1", "p9"]},
        "ontology": {"scope": "selected", "ids": ["o9"]},
        "memory": {"scopes": ["personal", "department"]},
        "employee": {"employeeId": "e9"},
        "model": {"modelInstanceId": "m9"},
    })
    markers = asyncio.run(validator.stale_references(tenant_id="t1", user_id="u1", document=document))
    assert markers == {
        "plugins": ["p9"],
        "ontology": ["o9"],
        "memory": ["department"],
        "employee": ["e9"],
        "model": ["m9"],
    }


def test_infrastructure_errors_are_not_reported_as_stale():
    validator = _validator(employee=Probe(error=RuntimeError("db down")))
    document = parse_document({"employee": {"employeeId": "e1"}})
    markers = asyncio.run(validator.stale_references(tenant_id="t1", user_id="u1", document=document))
    assert markers == {}
