from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import hooks as hooks_routes
from app.core.security import constant_time_equals
from app.services.hooks_store import HookRuleStore
from app.services.knowledge_preview_stream import safe_inline_type
from app.services.knowledge_storage import LocalStorageAdapter
from app.services.knowledge_preview_stream import preview_response


def test_empty_expected_secret_never_matches() -> None:
    assert constant_time_equals("", "") is False
    assert constant_time_equals("anything", "") is False
    assert constant_time_equals("same", "same") is True


def test_active_content_is_downloaded_not_inlined(tmp_path) -> None:
    assert safe_inline_type("text/html", "page.html") == ("application/octet-stream", False)
    assert safe_inline_type("text/plain", "page.html") == ("application/octet-stream", False)
    assert safe_inline_type("image/svg+xml", "icon.svg") == ("application/octet-stream", False)
    assert safe_inline_type("application/pdf", "doc.pdf") == ("application/pdf", True)

    (tmp_path / "x.html").write_text("<script>alert(1)</script>", encoding="utf-8")
    storage = LocalStorageAdapter(str(tmp_path))
    app = FastAPI()

    @app.get("/preview")
    def preview():
        return preview_response(
            storage=storage,
            storage_key="x.html",
            media_type="text/html",
            filename="x.html",
        )

    response = TestClient(app).get("/preview")
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["content-type"].startswith("application/octet-stream")
    assert response.headers["x-content-type-options"] == "nosniff"


def test_hooks_cross_tenant_access_is_hidden(monkeypatch) -> None:
    shared = HookRuleStore()
    import asyncio

    foreign = asyncio.run(
        shared.create(scope="tenant", rule_type="deny_tool", rule_config={"tool": "bash"}, tenant_id="t-2")
    )
    app = FastAPI()
    app.include_router(hooks_routes.router, prefix="/api")
    app.dependency_overrides[hooks_routes.get_current_admin_user] = lambda: {"tenant_id": "t-1"}
    monkeypatch.setattr(hooks_routes, "_store", lambda _user: shared)
    client = TestClient(app)

    assert client.get(f"/api/hooks/rules/{foreign.rule_id}").status_code == 404
    assert client.patch(f"/api/hooks/rules/{foreign.rule_id}", json={"enabled": False}).status_code == 404
    assert client.delete(f"/api/hooks/rules/{foreign.rule_id}").status_code == 404
    assert asyncio.run(shared.get(foreign.rule_id)) is not None
