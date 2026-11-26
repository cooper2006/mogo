"""066 与 065 的接缝：偏好常驻集合如何参与编译，且不回归既有语义。"""

from __future__ import annotations

import asyncio

from app.dsh_runtime.profile import compiler as compiler_module

INSTANCE = {
    "_id": "model-a", "tenant_id": "tenant-a", "model_name": "m", "display_name": "M",
    "capabilities": ["chat"], "max_context_tokens": 100, "status": "active",
}
PROVIDER = {"_id": "provider-a", "provider_type": "openai_compatible", "name": "P", "status": "active"}
PLUGINS = tuple(
    {
        "installation_id": plugin_id, "name": name, "version": "1", "spec": f"{name}@1",
        "source_scope": "personal", "tool_names": [f"{name}_tool"],
        "deferred_tool_contracts": [
            {"name": f"{name}_tool", "description": name, "schema": {"type": "object"}},
        ],
    }
    for plugin_id, name in (("p1", "one"), ("p2", "two"))
)


class Catalog:
    async def resolve(self, tenant_id, model_instance_id):
        return INSTANCE, PROVIDER


class PluginCatalog:
    def __init__(self, plugins=PLUGINS):
        self.plugins = plugins

    async def list_enabled(self, tenant_id, user_id):
        return self.plugins


def _compile(monkeypatch, *, on_demand: bool, **kwargs):
    monkeypatch.setattr(
        compiler_module, "uses_on_demand_runtime", lambda: asyncio.sleep(0, result=on_demand),
    )
    compiler = compiler_module.ModelProfileCompiler(Catalog(), plugin_catalog=PluginCatalog())
    return asyncio.run(compiler.compile(
        tenant_id="tenant-a", user_id="user-a", model_instance_id="model-a", **kwargs,
    ))


def test_preference_keeps_its_eager_plugins_resident_and_defers_the_rest(monkeypatch):
    snapshot = _compile(monkeypatch, on_demand=True, preferred_plugin_ids=("p1",))
    assert [plugin["name"] for plugin in snapshot.plugins] == ["one"]
    assert [plugin["name"] for plugin in snapshot.deferred_plugins] == ["two"]
    payload = snapshot.host_payload(gateway_url="g", access_token="t")
    assert payload["runtimePlacement"] == "deferred"


def test_selected_plugin_is_added_to_the_preference_resident_set(monkeypatch):
    snapshot = _compile(
        monkeypatch, on_demand=True, preferred_plugin_ids=("p1",), selected_plugin_id="p2",
    )
    assert [plugin["name"] for plugin in snapshot.plugins] == ["one", "two"]
    assert snapshot.deferred_plugins == ()
    assert "runtimePlacement" not in snapshot.host_payload(gateway_url="g", access_token="t")


def test_explicit_empty_preference_defers_everything_but_the_selection(monkeypatch):
    snapshot = _compile(monkeypatch, on_demand=True, preferred_plugin_ids=())
    assert snapshot.plugins == ()
    assert len(snapshot.deferred_plugins) == 2

    selected = _compile(monkeypatch, on_demand=True, preferred_plugin_ids=(), selected_plugin_id="p1")
    assert [plugin["name"] for plugin in selected.plugins] == ["one"]
    assert [plugin["name"] for plugin in selected.deferred_plugins] == ["two"]


def test_no_preference_keeps_the_065_behaviour(monkeypatch):
    # preferred_plugin_ids=None 是"没有插件偏好"，必须与 065 逐字段一致。
    plain = _compile(monkeypatch, on_demand=True)
    assert plain.plugins == ()
    assert len(plain.deferred_plugins) == 2

    selected = _compile(monkeypatch, on_demand=True, selected_plugin_id="p1")
    assert [plugin["name"] for plugin in selected.plugins] == ["one"]
    assert selected.deferred_plugins == ()


def test_preference_is_ignored_when_runtime_is_not_on_demand(monkeypatch):
    snapshot = _compile(monkeypatch, on_demand=False, preferred_plugin_ids=())
    assert len(snapshot.plugins) == 2
    assert snapshot.deferred_plugins == ()


def test_preference_is_ignored_outside_a_conversation(monkeypatch):
    snapshot = _compile(monkeypatch, on_demand=True, conversation=False, preferred_plugin_ids=())
    assert len(snapshot.plugins) == 2
    assert snapshot.deferred_plugins == ()


def test_unknown_preference_ids_never_leak_into_the_profile(monkeypatch):
    snapshot = _compile(monkeypatch, on_demand=True, preferred_plugin_ids=("p9",))
    assert snapshot.plugins == ()
    assert [plugin["name"] for plugin in snapshot.deferred_plugins] == ["one", "two"]


# ── 工具减法（066 FR-021 生效侧） ─────────────────────────────────────


def _tool(name: str, external_tool_id: str):
    from app.dsh_runtime.profile.tools import ToolProfileDefinition

    return ToolProfileDefinition(
        name=name,
        version="1",
        source_type="internal",
        external_tool_id=external_tool_id,
        description=f"{name} tool",
        risk_level="read",
    )

class ToolCompiler:
    def __init__(self, tools) -> None:
        self._tools = tools

    async def compile(self, tenant_id, user_id):  # noqa: D401 - 与真实契约同名
        return self._tools


def _compile_with_tools(monkeypatch, *, disabled_tool_ids=None):
    monkeypatch.setattr(
        compiler_module, "uses_on_demand_runtime", lambda: asyncio.sleep(0, result=True),
    )
    compiler = compiler_module.ModelProfileCompiler(
        Catalog(),
        tool_compiler=ToolCompiler((_tool("reader", "tool-read"), _tool("writer", "tool-write"))),
        plugin_catalog=PluginCatalog(),
    )
    return asyncio.run(compiler.compile(
        tenant_id="tenant-a", user_id="user-a", model_instance_id="model-a",
        disabled_tool_ids=disabled_tool_ids,
    ))


def _tool_names(snapshot) -> list[str]:
    return [item.name for item in snapshot.tools]


def test_disabled_tools_are_subtracted_by_external_id(monkeypatch):
    snapshot = _compile_with_tools(monkeypatch, disabled_tool_ids=("tool-write",))
    assert _tool_names(snapshot) == ["reader"]


def test_disabled_tools_match_tool_name_as_well(monkeypatch):
    snapshot = _compile_with_tools(monkeypatch, disabled_tool_ids=("reader",))
    assert _tool_names(snapshot) == ["writer"]


def test_no_disabled_tools_keeps_every_tool(monkeypatch):
    snapshot = _compile_with_tools(monkeypatch)
    assert _tool_names(snapshot) == ["reader", "writer"]


def test_unknown_disabled_tool_ids_change_nothing(monkeypatch):
    snapshot = _compile_with_tools(monkeypatch, disabled_tool_ids=("ghost",))
    assert _tool_names(snapshot) == ["reader", "writer"]
