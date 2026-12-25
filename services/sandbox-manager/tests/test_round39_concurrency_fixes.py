from __future__ import annotations

import threading
from pathlib import Path

import pytest

from app.plugin_runtimes import PluginRuntimes
from app.skill_environments import SkillEnvironments
from app.task_containers import TaskContainers


class EngineFake:
    def __init__(self) -> None:
        self.executed: list[str] = []
        self.removed: list[str] = []
        self.networks_removed: list[str] = []
        self.fail_remove_network = False
        self.fail_disconnect_network = False
        self.disconnected: list[str] = []

    def find_compose_service(self, project, service):
        return "proxy"

    def create_internal_network(self, name):
        return "network"

    def connect_network(self, *args):
        pass

    def create(self, name, payload):
        return "container"

    def start(self, container):
        pass

    def execute(self, container, command, timeout):
        assert container not in self.removed, "execute called on removed container"
        self.executed.append(container)
        return 0, b"ok", b""

    def kill(self, container):
        pass

    def remove(self, container):
        self.removed.append(container)

    def disconnect_network(self, network_id, container_id=None, aliases=None):
        if self.fail_disconnect_network:
            raise RuntimeError("docker disconnect 500")
        self.disconnected.append(str(container_id))

    def remove_network(self, network_id):
        if self.fail_remove_network:
            raise RuntimeError("docker remove network 500")
        self.networks_removed.append(network_id)

    def inspect(self, container):
        return {"Id": container}

    def image_id(self, name):
        return "sha256:base"

    def wait(self, container, timeout):
        return 1

    def logs(self, container):
        return bytes([2, 0, 0, 0, 0, 0, 0, 11]) + b"secret-token"


def _prepare_task(tmp_path: Path, task_id: str, call_ids: tuple[str, ...]) -> None:
    for call_id in call_ids:
        call = tmp_path / task_id / "work" / "calls" / call_id
        call.mkdir(parents=True)
        for filename in ("runner.py", "plugin.py", "stdin.json"):
            (call / filename).write_text("{}")


def _env(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_RUNTIME_ROOT", str(tmp_path / "runtime"))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")


def test_execute_detects_disposal_while_waiting_for_slot(tmp_path: Path, monkeypatch) -> None:
    _env(tmp_path, monkeypatch)
    monkeypatch.setenv("MOGO_SANDBOX_MAX_CONCURRENT", "1")
    task_id, call_id = "a" * 32, "b" * 32
    _prepare_task(tmp_path, task_id, (call_id,))
    engine = EngineFake()
    tasks = TaskContainers(engine)
    original_acquire = tasks.slots.acquire

    def dispose_during_wait(timeout=None):
        acquired = original_acquire(timeout=timeout)
        if acquired:
            tasks.dispose(task_id)
        return acquired

    monkeypatch.setattr(tasks.slots, "acquire", dispose_during_wait)
    with pytest.raises(RuntimeError, match="Sandbox task was disposed"):
        tasks.execute(task_id, call_id)
    assert engine.executed == []
    assert tasks._leases == {}


def test_dispose_releases_lease_when_network_cleanup_fails(tmp_path: Path, monkeypatch) -> None:
    _env(tmp_path, monkeypatch)
    task_id, call_id = "a" * 32, "b" * 32
    _prepare_task(tmp_path, task_id, (call_id,))
    engine = EngineFake()
    tasks = TaskContainers(engine)
    assert tasks.execute(task_id, call_id)["stdout"] == "ok"
    engine.fail_remove_network = True
    with pytest.raises(RuntimeError, match="remove network 500"):
        tasks.dispose(task_id)
    assert tasks._leases == {}
    store = tmp_path / ".manager-state" / "script-task-leases.json"
    assert task_id not in store.read_text(encoding="utf-8")


class PluginEngineFake(EngineFake):
    def __init__(self) -> None:
        super().__init__()
        self.cleaned = 0

    def disconnect_network(self, network_id, container_id=None, aliases=None):
        self.cleaned += 1
        if self.fail_disconnect_network:
            raise RuntimeError("docker disconnect 500")

    def remove_network(self, network_id):
        self.cleaned += 1
        if self.fail_remove_network:
            raise RuntimeError("docker remove network 500")


def test_plugin_dispose_releases_lease_even_when_cleanup_fails(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("MOGO_SANDBOX_RUNTIME_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path / "workspaces"))
    monkeypatch.setenv("MOGO_SANDBOX_RUNTIME_IMAGE", "dsh-test:1")
    monkeypatch.setenv("MOGO_SANDBOX_RUNTIME_VOLUME", "runtime-volume")
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "workspace-volume")
    engine = PluginEngineFake()
    pool = PluginRuntimes(engine)
    lease = pool.create("tenant:t:profile:p")
    engine.fail_remove_network = True
    with pytest.raises(RuntimeError, match="Sandbox cleanup failed"):
        pool.dispose(lease["lease_id"])
    assert pool._leases == {}
    assert pool._store.load() == {}
    engine.fail_remove_network = False
    assert pool.create("tenant:t:profile:p")["lease_id"] != lease["lease_id"]


def test_failed_skill_build_removes_network_when_disconnect_raises(tmp_path: Path, monkeypatch) -> None:
    digest = "d" * 64
    root = tmp_path / "skill-cache" / digest
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text("sample")
    (root / "package.json").write_text("{}")
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "test-workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")
    engine = EngineFake()
    engine.fail_disconnect_network = True
    environments = SkillEnvironments(engine)
    with pytest.raises(RuntimeError, match="docker disconnect 500"):
        environments._build(digest, "mogo-skill-deps:test")
    assert engine.networks_removed == ["network"]


def test_slot_timeout_disposes_newly_created_lease(tmp_path: Path, monkeypatch) -> None:
    _env(tmp_path, monkeypatch)
    monkeypatch.setenv("MOGO_SANDBOX_MAX_CONCURRENT", "1")
    task_id, call_id = "c" * 32, "d" * 32
    _prepare_task(tmp_path, task_id, (call_id,))
    engine = EngineFake()
    tasks = TaskContainers(engine)
    monkeypatch.setattr(tasks.slots, "acquire", lambda timeout=None: False)
    with pytest.raises(RuntimeError, match="queue wait timed out"):
        tasks.execute(task_id, call_id)
    assert tasks._leases == {}
    assert engine.removed == ["container"]
    assert engine.networks_removed == ["network"]
