"""Native DSH trajectory surface: tickets, launch, read-only relay and redirect."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.responses import Response
from starlette.requests import Request

from app.api.endpoints import dsh_plugin_ui, dsh_plugins
from app.api.principal import ApiPrincipal
from app.dsh_runtime.plugin_ui import service as plugin_ui_service
from app.dsh_runtime.plugin_ui.tickets import PluginUiTicket, PluginUiTickets


def _request(method="GET", query="", headers=()):
    return Request({"type": "http", "method": method, "scheme": "http",
                    "path": "/plugin-ui/", "query_string": query.encode(),
                    "headers": [(b"host", b"plugins.example:3100"), *headers]})


def test_native_ticket_is_scoped_to_session_and_view():
    tickets = PluginUiTickets("s" * 48)
    token = tickets.issue(tenant_id="tenant", user_id="user", plugin_id="",
                          plugin_version="", profile_version="p1",
                          kernel_session_id="dsh-1", native_view="trajectory")
    claim = tickets.verify(token)
    assert claim.native_view == "trajectory"
    assert claim.kernel_session_id == "dsh-1"
    assert claim.profile_version == "p1"
    assert (claim.tenant_id, claim.user_id) == ("tenant", "user")
    assert claim.plugin_id == ""
    base = {"tenant_id": "tenant", "user_id": "user", "plugin_id": "",
            "plugin_version": "", "profile_version": "p1",
            "native_view": "trajectory", "kernel_session_id": "dsh-1"}
    for overrides in ({"native_view": "chat"},
                      {"kernel_session_id": None},
                      {"profile_version": ""}):
        with pytest.raises(ValueError):
            tickets.issue(**{**base, **overrides})
    assert tickets.verify(tickets.issue(
        tenant_id="tenant", user_id="user", plugin_id="plugin",
        plugin_version="1.0.0", profile_version="profile")).native_view is None


def _native_service():
    service = plugin_ui_service.PluginUiService.__new__(plugin_ui_service.PluginUiService)
    service.tickets = PluginUiTickets("s" * 48)
    service._runtime_host_url = "http://runtime.invalid"
    service._runtime_host_token = "secret"
    service._http = object()
    return service


def test_launch_native_publishes_profile_hydrates_and_issues_native_ticket(monkeypatch):
    calls = []

    async def resolve(db, *, tenant_id, user_id, conversation_id):
        calls.append(("resolve", conversation_id))
        return "dsh-1"

    async def publish(**kwargs):
        calls.append(("publish", kwargs.get("activate")))
        return SimpleNamespace(profile_version="p1")

    async def ensure_runtime(**kwargs):
        calls.append(("runtime", kwargs.get("profile_version")))
        return SimpleNamespace(runtime_id="r1")

    async def hydrate(**kwargs):
        calls.append(("hydrate", kwargs.get("runtime_id")))

    monkeypatch.setattr(plugin_ui_service, "resolve_owned_kernel_session", resolve)
    monkeypatch.setattr(plugin_ui_service, "hydrate_owned_history", hydrate)
    monkeypatch.setattr(plugin_ui_service, "get_db", None, raising=False)
    import app.core.db as db_module
    monkeypatch.setattr(db_module, "get_db", lambda: object())
    service = _native_service()
    service._publisher = SimpleNamespace(publish_model_profile=publish)
    service._coordinator = SimpleNamespace(ensure_runtime=ensure_runtime)
    token, kernel_session_id = asyncio.run(service.launch_native(
        tenant_id="tenant", user_id="user", conversation_id="conv-1"))
    assert kernel_session_id == "dsh-1"
    assert calls == [("resolve", "conv-1"), ("publish", False), ("runtime", "p1"), ("hydrate", "r1")]
    claim = service.tickets.verify(token)
    assert (claim.native_view, claim.kernel_session_id, claim.tenant_id, claim.profile_version) == ("trajectory", "dsh-1", "tenant", "p1")
    with pytest.raises(HTTPException) as error:
        asyncio.run(service.launch_native(tenant_id="tenant", user_id="user",
                                          conversation_id="conv-1", view="other"))
    assert error.value.status_code == 400


def _proxy_service():
    service = _native_service()
    forwarded = []
    refreshed = []

    runtime_profiles = []

    async def ensure_runtime(**kwargs):
        runtime_profiles.append(kwargs.get("profile_version"))
        return SimpleNamespace(runtime_id="r1")

    async def refresh(runtime_id):
        refreshed.append(runtime_id)

    async def stream_proxy(request, suffix):
        forwarded.append((request.method, suffix))
        return SimpleNamespace(headers={})

    service._coordinator = SimpleNamespace(ensure_runtime=ensure_runtime,
                                           refresh_runtime_credentials=refresh)
    service._stream_proxy = stream_proxy
    return service, forwarded, refreshed, runtime_profiles


def _grant(native_view="trajectory", kernel_session_id="dsh-1"):
    return PluginUiTicket("tenant", "user", "", "", "p1", 0, kernel_session_id, native_view)


def test_proxy_native_relays_root_and_read_only_api():
    service, forwarded, refreshed, runtime_profiles = _proxy_service()
    asyncio.run(service.proxy_native(_grant(), _request(), ""))
    asyncio.run(service.proxy_native(_grant(), _request("POST", headers=[(b"content-type", b"application/json")], ), "api/session/list"))
    asyncio.run(service.proxy_native(
        _grant(), _request(), "plugins/@deepseek-ai/dsh-client-ui-react/client.react.js"))
    assert forwarded[0][1] == "/v1/runtimes/r1/native-ui/"
    assert forwarded[1][0] == "POST" and forwarded[1][1] == "/v1/runtimes/r1/native-ui/api/session/list"
    assert forwarded[2][1] == (
        "/v1/runtimes/r1/native-ui/plugins/@deepseek-ai/dsh-client-ui-react/client.react.js"
    )
    # Native UI RPCs are read-only; credential refresh would hit the
    # enterprise runtime's unsupported Model Gateway credential path.
    assert refreshed == []
    assert runtime_profiles and set(runtime_profiles) == {"p1"}
    for method, path, status in (("PUT", "api/session/list", 403), ("POST", "index.html", 403),
                                 ("GET", "../admin", 400)):
        with pytest.raises(HTTPException) as error:
            asyncio.run(service.proxy_native(_grant(), _request(method), path))
        assert error.value.status_code == status
    with pytest.raises(HTTPException) as error:
        asyncio.run(service.proxy_native(_grant(kernel_session_id=None), _request(), ""))
    assert error.value.status_code == 403
    with pytest.raises(HTTPException) as error:
        asyncio.run(service.proxy(_grant(), _request(), ""))
    assert error.value.status_code == 403


def test_native_launch_redirect_sets_landing_parameters_and_cookie(monkeypatch):
    tickets = PluginUiTickets("s" * 48)
    token = tickets.issue(tenant_id="tenant", user_id="user", plugin_id="",
                          plugin_version="", profile_version="p1",
                          kernel_session_id="dsh-1", native_view="trajectory")
    service = SimpleNamespace(tickets=tickets)
    monkeypatch.setattr(dsh_plugin_ui, "_service", lambda: service)
    response = asyncio.run(dsh_plugin_ui.launch(
        _request("GET", "ticket=x&locale=zh&theme=dark"), token))
    assert response.status_code == 303
    location = response.headers["location"]
    for part in ("surface=native", "view=trajectory", "session=dsh-1", "locale=zh", "theme=dark"):
        assert part in location
    assert "movo_plugin_ui=" in response.headers["set-cookie"]


def test_native_launch_endpoint_requires_end_user_and_returns_launch_url(monkeypatch):
    async def allowed(*_args, **_kwargs):
        return None

    async def launch_native(**kwargs):
        assert kwargs["conversation_id"] == "conv-1"
        return "ticket-1", "dsh-1"

    monkeypatch.setattr(dsh_plugins, "_require_personal_execution", allowed)
    monkeypatch.setattr(dsh_plugins, "plugin_ui_public_origin", lambda request: "http://plugins.example:3100")
    monkeypatch.setattr(dsh_plugins.dsh_runtime_application, "require_plugin_ui",
                        lambda: SimpleNamespace(launch_native=launch_native))
    principal = ApiPrincipal(kind="end_user", tenant_id="tenant-a", user_id="user-a")
    body = dsh_plugins.NativeTrajectoryLaunchRequest(conversationId="conv-1")
    result = asyncio.run(dsh_plugins.launch_native_trajectory(body, _request(), principal))
    assert result == {"code": 0, "message": "success", "data": {
        "url": "http://plugins.example:3100/launch?ticket=ticket-1", "kernelSessionId": "dsh-1"}}
    admin = ApiPrincipal(kind="admin_service", tenant_id="tenant-a")
    with pytest.raises(HTTPException) as error:
        asyncio.run(dsh_plugins.launch_native_trajectory(body, _request(), admin))
    assert error.value.detail == "personal_plugin_user_required"


def test_proxy_plugin_page_routes_native_ticket_and_rejects_cross_origin_post(monkeypatch):
    tickets = PluginUiTickets("s" * 48)
    token = tickets.issue(tenant_id="tenant", user_id="user", plugin_id="",
                          plugin_version="", profile_version="p1",
                          kernel_session_id="dsh-1", native_view="trajectory")
    routed = []

    async def proxy_native(ticket, request, path):
        routed.append((ticket.native_view, ticket.kernel_session_id, path))
        return Response("ok")

    service = SimpleNamespace(tickets=tickets, proxy_native=proxy_native)
    monkeypatch.setattr(dsh_plugin_ui, "_service", lambda: service)
    request = _request("GET", headers=[(b"cookie", f"movo_plugin_ui={token}".encode())])
    response = asyncio.run(dsh_plugin_ui.proxy_plugin_page(request, ""))
    assert response.body == b"ok"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert routed == [("trajectory", "dsh-1", "")]
    post = _request("POST", headers=[(b"cookie", f"movo_plugin_ui={token}".encode()),
                                     (b"origin", b"http://evil.example")])
    with pytest.raises(HTTPException) as error:
        asyncio.run(dsh_plugin_ui.proxy_plugin_page(post, "api/session/list"))
    assert error.value.status_code == 403
    assert error.value.detail == "plugin_ui_origin_denied"
