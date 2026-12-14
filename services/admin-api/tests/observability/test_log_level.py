"""023 T026 regression coverage for the runtime log-level endpoint."""
from __future__ import annotations

import logging

import pytest
import structlog
from fastapi.testclient import TestClient

from app.api.deps import get_current_platform_admin
from app.main import create_app


@pytest.fixture
def app():
    instance = create_app()
    instance.dependency_overrides[get_current_platform_admin] = lambda: {
        "tenant_id": "__platform__",
        "username": "platform",
    }
    return instance


@pytest.fixture
def client(app):
    return TestClient(app)


def test_log_level_endpoint_switches(client):
    resp = client.post("/admin/log-level", json={"level": "debug"})
    assert resp.status_code == 200
    assert resp.json()["level"] == "DEBUG"

    log = structlog.get_logger("test_log_level_switch")
    log.debug("debug message after switch")

    resp = client.post("/admin/log-level", json={"level": "info"})
    assert resp.status_code == 200


def test_log_level_endpoint_rejects_invalid(client):
    resp = client.post("/admin/log-level", json={"level": "not_a_level"})
    assert resp.status_code == 400
    assert "invalid log level" in resp.json()["detail"]


def test_log_level_endpoint_requires_body(client):
    resp = client.post("/admin/log-level")
    assert resp.status_code == 422


def test_log_level_requires_platform_admin_authentication():
    client = TestClient(create_app())
    resp = client.post("/admin/log-level", json={"level": "info"})
    assert resp.status_code == 401


def test_log_level_rejects_tenant_admin():
    instance = create_app()
    instance.dependency_overrides[get_current_platform_admin] = lambda: {
        "tenant_id": "tenant-a",
        "username": "tenant-admin",
    }
    client = TestClient(instance)
    resp = client.post("/admin/log-level", json={"level": "info"})
    assert resp.status_code == 403


def test_log_level_rejects_debug_in_production(client, monkeypatch):
    monkeypatch.setattr("app.main.resolve_runtime_profile", lambda: "prod")
    root = logging.getLogger()
    previous = root.level
    root.setLevel(logging.WARNING)
    try:
        resp = client.post("/admin/log-level", json={"level": "debug"})
        assert resp.status_code == 403
        assert "disabled in production" in resp.json()["detail"]
        assert root.level == logging.WARNING
    finally:
        root.setLevel(previous)
