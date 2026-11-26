"""067 会话内能力选择：规范化与零回归口径的单元测试。

对应 ``specs/067-composer-capability-picker/spec.md`` 的 FR-005 / FR-011 /
FR-014 / FR-015 与 Q3、Q6。这些测试全部是纯函数级，不需要数据库。
"""

from app.capability_preferences.turn_selection import (
    MEMORY_SCOPES,
    ONTOLOGY_SCOPE_ALL,
    ONTOLOGY_SCOPE_SELECTED,
    ONTOLOGY_SELECTION_LIMIT,
    PLUGIN_SELECTION_LIMIT,
    TurnCapabilitySelection,
    normalize_memory_scope,
    normalize_ontology_scope,
    normalize_selection,
)


class TestPluginIds:
    def test_strips_dedups_and_preserves_order(self):
        selection = normalize_selection(plugin_ids=[" p2 ", "p1", "p2", "", None])
        assert selection.plugin_ids == ("p2", "p1")

    def test_accepts_scalar_string(self):
        assert normalize_selection(plugin_ids="p1").plugin_ids == ("p1",)

    def test_none_and_blank_are_no_selection(self):
        assert normalize_selection(plugin_ids=None).plugin_ids == ()
        assert normalize_selection(plugin_ids=[]).plugin_ids == ()
        assert normalize_selection(plugin_ids=["", "  "]).plugin_ids == ()

    def test_limit_protects_payload_size(self):
        raw = [f"p{index}" for index in range(PLUGIN_SELECTION_LIMIT + 10)]
        assert len(normalize_selection(plugin_ids=raw).plugin_ids) == PLUGIN_SELECTION_LIMIT


class TestOntology:
    def test_all_drops_ids(self):
        selection = normalize_selection(ontology_scope="all", ontology_ids=["o1"])
        assert selection.ontology_scope == ONTOLOGY_SCOPE_ALL
        assert selection.ontology_ids == ()
        assert selection.ontology_unrestricted is True

    def test_selected_keeps_ids(self):
        selection = normalize_selection(ontology_scope="selected", ontology_ids=["o1", "o1", "o2"])
        assert selection.ontology_scope == ONTOLOGY_SCOPE_SELECTED
        assert selection.ontology_ids == ("o1", "o2")
        assert selection.ontology_unrestricted is False

    def test_selected_without_ids_equals_all(self):
        """spec Q3：指定但清空 = 全部。"""
        selection = normalize_selection(ontology_scope="selected", ontology_ids=[])
        assert selection.ontology_unrestricted is True

    def test_unknown_scope_falls_back_to_all(self):
        assert normalize_ontology_scope("whatever") == ONTOLOGY_SCOPE_ALL
        assert normalize_selection(ontology_scope="whatever", ontology_ids=["o1"]).ontology_ids == ()

    def test_ids_limit(self):
        raw = [f"o{index}" for index in range(ONTOLOGY_SELECTION_LIMIT + 5)]
        selection = normalize_selection(ontology_scope="selected", ontology_ids=raw)
        assert len(selection.ontology_ids) == ONTOLOGY_SELECTION_LIMIT


class TestMemoryScope:
    def test_accepts_the_three_tiers(self):
        for tier in MEMORY_SCOPES:
            assert normalize_memory_scope(tier) == tier

    def test_is_case_insensitive(self):
        assert normalize_memory_scope("Personal") == "personal"

    def test_unknown_values_degrade_to_unspecified(self):
        """SC-005：非法档位不报 4xx，按"未指定"处理。"""
        assert normalize_memory_scope("tenant") is None
        assert normalize_memory_scope(None) is None
        assert normalize_memory_scope("") is None


class TestTurnContext:
    def test_empty_selection_writes_nothing(self):
        """FR-014 零回归：未声明任何能力时不写 turn_context 键。"""
        selection = normalize_selection()
        assert selection.is_empty is True
        assert selection.turn_context() == {}

    def test_plugin_selection_only_sets_plugin_key(self):
        context = normalize_selection(plugin_ids=["p1"]).turn_context()
        assert context == {"selected_plugin_ids": ["p1"]}

    def test_ontology_selected_sets_scope_and_ids(self):
        context = normalize_selection(ontology_scope="selected", ontology_ids=["o1"]).turn_context()
        assert context == {"ontology_scope": "selected", "ontology_ids": ["o1"]}

    def test_ontology_all_sets_no_key(self):
        assert normalize_selection(ontology_scope="all", ontology_ids=["o1"]).turn_context() == {}

    def test_memory_scope_sets_single_key(self):
        assert normalize_selection(memory_scope="project").turn_context() == {"memory_scope": "project"}

    def test_dataclass_defaults_are_conservative(self):
        default = TurnCapabilitySelection()
        assert default.is_empty is True
        assert default.ontology_unrestricted is True
