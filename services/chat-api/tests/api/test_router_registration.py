"""Import-level proof that the session-share router is mounted under /api/v1.

The session-share router must be registered under the same ``/api/v1`` prefix
as other routers (025 T045 版本化迁移后业务路由主版本前缀为 ``/api/v1``;
旧 ``/api`` 路径由 ``LegacyApiRedirectMiddleware`` 301/308 重定向过来)。
FastAPI 0.141 stores included routers lazily, while older versions flatten
their routes into ``app.routes``. Cover both layouts.
"""

from __future__ import annotations

import fastapi.routing
from fastapi.routing import APIRoute

from app.api.endpoints import session_shares
from app.main import app


def test_session_share_router_mounted_under_api_prefix() -> None:
    included_router = getattr(fastapi.routing, "_IncludedRouter", None)
    if included_router is None:
        mounted = {
            (method, route.path)
            for route in app.routes
            if isinstance(route, APIRoute)
            for method in route.methods
        }
    else:
        included = [
            route
            for route in app.routes
            if isinstance(route, included_router)
            and route.original_router is session_shares.router
        ]
        assert included, "session_shares.router is not registered in app.main"
        mounted = {
            (method, ctx.path)
            for ctx in included[0].effective_candidates()
            if isinstance(ctx.original_route, APIRoute)
            for method in ctx.original_route.methods
        }
    expected = {
        ("POST", "/api/v1/sessions/{session_id}/share"),
        ("POST", "/api/v1/session-shares/{token}/join"),
        ("DELETE", "/api/v1/sessions/{session_id}/share"),
        ("GET", "/api/v1/sessions/{session_id}/participants"),
        ("DELETE", "/api/v1/sessions/{session_id}/participants/me"),
        ("DELETE", "/api/v1/sessions/{session_id}/participants/{user_id}"),
    }
    missing = expected - mounted
    assert not missing, f"session-share routes missing under /api/v1: {sorted(missing)}"


def test_legacy_api_prefix_redirects_to_v1() -> None:
    """旧 ``/api`` 前缀必须仍能到达业务路由（由 Legacy 重定向中间件承接）。

    前端 ``baseURL`` 仍为 ``/askai-api/api``，存量消费方也仍打旧路径；
    迁移期若中间件缺失或口径变了，前端分享/会话类操作会整体 404。
    """

    from fastapi.testclient import TestClient

    client = TestClient(app)
    response = client.post(
        "/api/sessions/x/share",
        json={},
        follow_redirects=False,
    )
    assert response.status_code == 308, (
        "非 GET 的旧 /api 路径必须用 308 保留方法与请求体，"
        f"实际 {response.status_code}"
    )
    assert response.headers.get("location") == "/api/v1/sessions/x/share"
