import asyncio

from app.dsh_runtime.profile import plugins as plugin_module
from app.dsh_runtime.profile.models import RuntimeProfileSnapshot


class Cursor:
    def __init__(self, rows):
        self.rows = rows

    def sort(self, _order):
        return self

    async def to_list(self, *, length):
        return self.rows


class Collection:
    def __init__(self, rows):
        self.rows = rows
        self.query = None

    def find(self, query):
        self.query = query
        return Cursor(self.rows)


class Database:
    def __init__(self, rows):
        self.dsh_plugin_installations = Collection(rows)


def test_personal_plugin_overrides_same_named_enterprise_plugin(monkeypatch):
    db = Database([
        {"_id": "org-id", "name": "shared", "version": "1.0.0", "spec": "shared@1.0.0", "owner_user_id": "", "engine": "dsh", "tool_names": ["enterprise_tool"]},
        {"_id": "personal-id", "name": "shared", "version": "2.0.0", "spec": "shared@2.0.0", "owner_user_id": "user-a", "engine": "dsh", "tool_names": ["personal_tool"]},
    ])
    monkeypatch.setattr(plugin_module, "get_db", lambda: db)

    effective = asyncio.run(plugin_module.MongoPluginCatalog().list_enabled("tenant-a", "user-a"))

    assert db.dsh_plugin_installations.query == {
        "tenant_id": "tenant-a", "$or": [{"enabled": True}, {"owner_user_id": ""}],
        "owner_user_id": {"$in": ["", "user-a"]}, "engine": "dsh",
    }
    assert effective == ({
        "installation_id": "personal-id",
        "name": "shared", "version": "2.0.0", "spec": "shared@2.0.0",
        "source_scope": "personal", "tool_names": ["personal_tool"],
        "web_routes": [], "client_modules": [], "remote_endpoints": [],
    },)


def test_uploaded_plugin_profile_carries_immutable_archive_reference(monkeypatch):
    archive_id = "a" * 32
    digest = "b" * 64
    monkeypatch.setattr(plugin_module, "get_db", lambda: Database([{
        "name": "uploaded", "version": "1.0.0", "spec": f"archive:{digest}",
        "_id": "uploaded-id", "owner_user_id": "", "engine": "dsh", "tool_names": ["uploaded_tool"],
        "archive_id": archive_id, "archive_digest": digest,
    }]))
    plugins = asyncio.run(plugin_module.MongoPluginCatalog().list_enabled("tenant-a", "user-a"))
    assert plugins[0]["archive_id"] == archive_id
    # 归档摘要是「不可变引用」的唯一载体：它进 plugin_versions，归档一变版本串就变，
    # Runtime Profile 随之失效重建。Snapshot 本身只保存版本串（secret-free），
    # 不持有插件明细——明细由 RuntimeProfileResolver 组装进 host payload。
    versions = plugin_module.plugin_versions(plugins)
    assert digest in versions[0]
    snapshot = RuntimeProfileSnapshot(
        profile_version="rp-test", content_hash="0" * 64, tenant_id="tenant-a",
        model_source_tenant_id="tenant-a", model_instance_id="model", provider_id="provider",
        provider_type="openai_compatible", provider_name="provider", model_name="model",
        display_name="model", capabilities=(), plugin_versions=versions,
    )
    assert snapshot.plugin_versions == versions
    payload = snapshot.host_payload(gateway_url="http://model", access_token="token")
    assert payload["profileVersion"] == "rp-test"




def test_plugin_profile_carries_the_browser_surface_the_runtime_host_enforces(monkeypatch):
    monkeypatch.setattr(plugin_module, "get_db", lambda: Database([{
        "_id": "install-1", "name": "panel", "version": "1.0.0", "spec": "panel@1.0.0",
        "owner_user_id": "", "engine": "dsh", "tool_names": [],
        "availability": {"status": "verified", "capabilities": {
            "clientModules": [{"id": "plugin-view", "rev": "abc"}],
            "webRoutes": [{"kind": "prefix", "path": "/panel"},
                          {"kind": "exact", "path": "/connect"}],
            "remoteEndpoints": ["panel/list", "panel/read"],
        }},
    }]))

    plugins = asyncio.run(plugin_module.MongoPluginCatalog().list_enabled("tenant-a", "user-a"))

    assert plugins[0]["installation_id"] == "install-1"
    assert plugins[0]["client_modules"] == [{"id": "plugin-view", "rev": "abc"}]
    assert plugins[0]["web_routes"] == [
        {"kind": "prefix", "path": "/panel"},
        {"kind": "exact", "path": "/connect"},
    ]
    assert plugins[0]["remote_endpoints"] == ["panel/list", "panel/read"]


def test_plugin_profile_drops_malformed_browser_surface_entries(monkeypatch):
    monkeypatch.setattr(plugin_module, "get_db", lambda: Database([{
        "_id": "install-2", "name": "panel", "version": "1.0.0", "spec": "panel@1.0.0",
        "owner_user_id": "", "engine": "dsh", "tool_names": [],
        "availability": {"capabilities": {
            "clientModules": [{"rev": "abc"}, "nope"],
            "webRoutes": [{"kind": "regex", "path": "/panel"}, {"kind": "prefix"}],
            "remoteEndpoints": ["panel/list", 7],
        }},
    }]))

    plugins = asyncio.run(plugin_module.MongoPluginCatalog().list_enabled("tenant-a", "user-a"))

    assert plugins[0]["client_modules"] == []
    assert plugins[0]["web_routes"] == []
    assert plugins[0]["remote_endpoints"] == ["panel/list"]
