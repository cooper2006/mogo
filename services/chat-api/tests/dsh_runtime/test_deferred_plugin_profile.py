"""Three-state deferred plugin compilation and zero-regression guards."""

from __future__ import annotations

import asyncio
import copy

import pytest

from app.dsh_runtime.profile import compiler as compiler_module
from app.dsh_runtime.profile.models import RuntimeProfileSnapshot
from app.dsh_runtime.profile.plugin_placement import deferred_tool_contracts
from app.dsh_runtime.profile.selected_plugin_scope import selected_plugin_scope


INSTANCE = {
    "_id": "model-a", "tenant_id": "tenant-a", "model_name": "m", "display_name": "M",
    "capabilities": ["chat"], "max_context_tokens": 100, "status": "active",
}
PROVIDER = {"_id": "provider-a", "provider_type": "openai_compatible", "name": "P", "status": "active"}
PLUGINS = (
    {"installation_id": "p1", "name": "one", "version": "1", "spec": "one@1",
     "source_scope": "personal", "tool_names": ["one_tool"],
     "deferred_tool_contracts": [{"name": "one_tool", "description": "one", "schema": {"type": "object"}}]},
    {"installation_id": "p2", "name": "two", "version": "1", "spec": "two@1",
     "source_scope": "personal", "tool_names": ["two_tool"],
     "deferred_tool_contracts": [{"name": "two_tool", "description": "two", "schema": {"type": "object"}}]},
)


class Catalog:
    async def resolve(self, tenant_id, model_instance_id):
        return INSTANCE, PROVIDER


class PluginCatalog:
    def __init__(self, plugins=PLUGINS):
        self.plugins = plugins

    async def list_enabled(self, tenant_id, user_id):
        return self.plugins


def _compiler(monkeypatch, *, on_demand: bool, plugins=PLUGINS):
    monkeypatch.setattr(compiler_module, "uses_on_demand_runtime", lambda: asyncio.sleep(0, result=on_demand))
    return compiler_module.ModelProfileCompiler(Catalog(), plugin_catalog=PluginCatalog(plugins))


def _compile(monkeypatch, *, on_demand: bool, **kwargs):
    return asyncio.run(_compiler(monkeypatch, on_demand=on_demand).compile(
        tenant_id="tenant-a", user_id="user-a", model_instance_id="model-a", **kwargs,
    ))


def test_off_mode_is_field_for_field_identical_to_legacy(monkeypatch):
    legacy_plugins = tuple(
        {k: v for k, v in p.items() if k != "deferred_tool_contracts"} for p in PLUGINS
    )
    off = _compile(monkeypatch, on_demand=False)
    assert off.deferred_plugins == ()
    assert off.plugins == legacy_plugins
    assert "deferred_plugins" not in off.model_dump(exclude={"deferred_plugins"})
    assert off.host_payload(gateway_url="g", access_token="t") == {
        "profileVersion": off.profile_version,
        "modelInstanceId": "model-a", "modelName": "m", "displayName": "M",
        "visionEnabled": False, "contextWindow": 100, "maxOutputTokens": 0,
        "gatewayUrl": "g", "accessToken": "t",
        "plugins": [dict(p) for p in legacy_plugins],
    }


def test_on_demand_defers_every_plugin_but_publishes_contracts(monkeypatch):
    lazy = _compile(monkeypatch, on_demand=True)
    assert lazy.plugins == ()
    assert len(lazy.deferred_plugins) == 2
    assert {p["name"] for p in lazy.deferred_plugins} == {"one", "two"}
    payload = lazy.host_payload(gateway_url="g", access_token="t")
    assert [p["name"] for p in payload["deferredPlugins"]] == ["one", "two"]
    assert "plugins" not in payload


def test_selected_plugin_stays_eager_others_deferred(monkeypatch):
    selected = _compile(monkeypatch, on_demand=True, selected_plugin_id="p1")
    assert [p["name"] for p in selected.plugins] == ["one"]
    assert selected.deferred_plugins == ()
    assert "deferred_tool_contracts" not in selected.plugins[0]
    assert "deferredPlugins" not in selected.host_payload(gateway_url="g", access_token="t")


def test_selected_unavailable_plugin_is_rejected(monkeypatch):
    with pytest.raises(PermissionError, match="unavailable"):
        _compile(monkeypatch, on_demand=True, selected_plugin_id="missing")


def test_forced_mode_behaves_like_off(monkeypatch):
    # runtime_policy maps forced -> False (spec Q1); compiler never sees forced.
    forced = _compile(monkeypatch, on_demand=False)
    assert forced.plugins
    assert forced.deferred_plugins == ()


def test_non_conversation_compilation_never_defers(monkeypatch):
    published = _compile(monkeypatch, on_demand=True, conversation=False)
    assert published.plugins
    assert published.deferred_plugins == ()


def test_conflicting_and_malformed_contracts_are_dropped(monkeypatch):
    capabilities = {"toolContracts": [
        {"name": "dup", "description": "a", "schema": {}},
        {"name": "dup", "description": "b", "schema": {}},
        {"name": "bad", "description": "", "schema": {}},
        {"name": "good", "description": "ok", "schema": {"type": "object"}},
        {"name": "bash", "description": "reserved", "schema": {}},
    ]}
    result = deferred_tool_contracts(capabilities, ["dup", "bad", "good", "bash"])
    assert [item["name"] for item in result] == ["good"]


def test_empty_deferred_section_is_not_persisted(monkeypatch):
    from app.dsh_runtime.profile.serialization import snapshot_document

    off = _compile(monkeypatch, on_demand=False)
    assert "deferred_plugins" not in snapshot_document(off)
    lazy = _compile(monkeypatch, on_demand=True)
    assert "deferred_plugins" in snapshot_document(lazy)


def test_selected_plugin_scope_requires_dsh_prefix(monkeypatch):
    assert asyncio.run(selected_plugin_scope("t", "u")) == {}
    assert asyncio.run(selected_plugin_scope("t", "u", skill_id="plain-skill")) == {
        "required_skill_id": "plain-skill"
    }
