"""066 偏好文档：结构、别名、两态互斥与容错解析。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.capability_preferences.document import (
    ONTOLOGY_SCOPE_SELECTED,
    PreferenceDocument,
    dump_preferences,
    empty_document,
    is_empty,
    parse_document,
)
from app.capability_preferences.validation import PreferenceValidationError, parse_request


def test_empty_document_is_the_identity_element():
    document = parse_document(None)
    assert is_empty(document)
    assert dump_preferences(document) == dump_preferences(empty_document())
    assert dump_preferences(document)["plugins"] == {"enabled": [], "modes": {}}
    assert dump_preferences(document)["ontology"] == {"scope": "all", "ids": []}


def test_camel_case_aliases_round_trip():
    raw = {
        "knowledge": {"baseIds": ["kb-1"], "qaEnabled": True},
        "employee": {"employeeId": "emp-1"},
        "model": {"modelInstanceId": "model-1"},
        "memory": {"scopes": ["personal", "project"], "autoSediment": False},
    }
    document = parse_document(raw)
    assert dump_preferences(document) == {
        "skills": {"enabled": []},
        "plugins": {"enabled": [], "modes": {}},
        "knowledge": {"baseIds": ["kb-1"], "qaEnabled": True},
        "memory": {"scopes": ["personal", "project"], "autoSediment": False},
        "employee": {"employeeId": "emp-1"},
        "model": {"modelInstanceId": "model-1"},
        "tools": {"disabled": []},
        "ontology": {"scope": "all", "ids": []},
    }
    assert not is_empty(document)


def test_unknown_segment_and_unknown_field_are_rejected():
    with pytest.raises(ValidationError):
        PreferenceDocument.model_validate({"bogus": {}})
    with pytest.raises(ValidationError):
        PreferenceDocument.model_validate({"plugins": {"enabled": [], "extra": 1}})


def test_ids_are_trimmed_deduplicated_and_ordered():
    document = parse_document({"plugins": {"enabled": [" p1 ", "p1", "p2"]}})
    assert document.plugins.enabled == ["p1", "p2"]


def test_plugin_mode_values_are_constrained():
    with pytest.raises(ValidationError):
        PreferenceDocument.model_validate({"plugins": {"modes": {"p1": "resident"}}})


def test_ontology_two_states_are_exclusive():
    with pytest.raises(ValidationError):
        PreferenceDocument.model_validate({"ontology": {"scope": "all", "ids": ["o1"]}})
    selected = parse_document({"ontology": {"scope": ONTOLOGY_SCOPE_SELECTED, "ids": ["o1"]}})
    assert selected.ontology.scope == ONTOLOGY_SCOPE_SELECTED
    assert selected.ontology.ids == ["o1"]


def test_parse_document_drops_a_corrupt_segment_instead_of_failing():
    document = parse_document({"plugins": {"modes": {"p1": "nope"}}, "memory": {"scopes": ["personal"]}})
    assert document.plugins.enabled == []
    assert document.plugins.modes == {}
    assert document.memory.scopes == ["personal"]


def test_parse_document_never_raises_on_garbage():
    for garbage in (None, [], "x", 42, {"plugins": "x"}):
        assert is_empty(parse_document(garbage)) or isinstance(parse_document(garbage), PreferenceDocument)


def test_tools_enable_is_rejected_with_a_code():
    with pytest.raises(PreferenceValidationError) as rejected:
        parse_request({"tools": {"enabled": ["shell"]}})
    assert rejected.value.code == "tool_enable_forbidden"
    assert rejected.value.status_code == 422


def test_parse_request_reports_invalid_structure():
    with pytest.raises(PreferenceValidationError) as rejected:
        parse_request({"memory": {"scopes": ["galaxy"]}})
    assert rejected.value.code == "invalid_preferences"

    with pytest.raises(PreferenceValidationError) as not_object:
        parse_request(["not", "an", "object"])
    assert not_object.value.code == "invalid_preferences"
