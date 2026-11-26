from __future__ import annotations

from fastapi.testclient import TestClient

from app import main


def test_queue_setting_requires_manager_token(monkeypatch) -> None:
    monkeypatch.setenv("MOGO_SANDBOX_MANAGER_TOKEN", "a" * 64)
    client = TestClient(main.app)
    assert client.put("/v1/settings", json={"max_pending": 3}).status_code == 401


def test_queue_setting_is_validated_and_applied(monkeypatch) -> None:
    monkeypatch.setenv("MOGO_SANDBOX_MANAGER_TOKEN", "a" * 64)

    class JobsFake:
        def set_max_pending(self, value):
            return {"max_pending": value}

    monkeypatch.setattr(main, "jobs", lambda: JobsFake())
    client = TestClient(main.app)
    headers = {"Authorization": f"Bearer {'a' * 64}"}
    assert client.put("/v1/settings", json={"max_pending": 101}, headers=headers).status_code == 422
    response = client.put("/v1/settings", json={"max_pending": 3}, headers=headers)
    assert response.status_code == 200
    assert response.json() == {"max_pending": 3}


def test_runtime_mode_read_write_and_validation(monkeypatch, tmp_path) -> None:
    from app.settings_store import SettingsStore

    monkeypatch.setenv("MOGO_SANDBOX_MANAGER_TOKEN", "a" * 64)
    fake = _JobsWithSettings()
    monkeypatch.setattr(main, "jobs", lambda: fake)
    client = TestClient(main.app)
    headers = {"Authorization": f"Bearer {'a' * 64}"}

    assert client.get("/v1/settings").status_code == 401
    assert client.get("/v1/settings", headers=headers).json() == {
        "max_pending": 8, "runtime_mode": "off",
    }
    assert client.put("/v1/settings", json={"runtime_mode": "bogus"}, headers=headers).status_code == 422
    assert client.put("/v1/settings", json={"runtime_mode": "on_demand"}, headers=headers).status_code == 200
    assert client.get("/v1/settings", headers=headers).json()["runtime_mode"] == "on_demand"
    assert client.put("/v1/settings", json={"runtime_mode": "off"}, headers=headers).status_code == 200

    # The two settings share one JSON file; one write must not erase the other.
    store = SettingsStore(tmp_path)
    store.save_max_pending(5)
    store.save_runtime_mode("on_demand")
    assert store.max_pending(8) == 5
    assert store.runtime_mode() == "on_demand"
    store.save_max_pending(6)
    assert store.runtime_mode() == "on_demand"
    assert store.runtime_mode("off") == "on_demand"
    (tmp_path / "sandbox-settings.json").write_text('{"runtime_mode": "bogus"}', encoding="utf-8")
    assert store.runtime_mode() == "off"  # fail-closed on a bad persisted value


class _JobsWithSettings:
    def __init__(self) -> None:
        self.runtime_mode = "off"

    def settings(self):
        return {"max_pending": 8, "runtime_mode": self.runtime_mode}

    def set_runtime_mode(self, value):
        self.runtime_mode = value
        return self.settings()

    def set_max_pending(self, value):
        return {"max_pending": value}

