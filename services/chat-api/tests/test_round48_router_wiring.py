"""Round 48: routers added by the v0.3.0 merge must stay reachable over HTTP."""
from app.main import app


def test_merged_frontend_routes_are_mounted():
    paths = set(app.openapi()["paths"])
    assert "/api/v1/models/reasoning-preference" in paths
    assert "/api/v1/conversation-groups" in paths
    assert "/api/v1/auth/password/change" in paths
    assert "/api/v1/auth/sso/providers" in paths
