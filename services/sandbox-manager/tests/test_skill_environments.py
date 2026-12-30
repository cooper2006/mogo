from pathlib import Path
from concurrent.futures import Future

import pytest

from app.skill_environments import DependencyPreparationError, SkillEnvironments


class ImageEngine:
    def __init__(self):
        self.images = {"base:latest": "sha256:base"}
        self.created = None
        self.wait_timeout = None

    def image_id(self, name):
        return self.images.get(name)

    def find_compose_service(self, project, service):
        return "proxy"

    def create_internal_network(self, name):
        return "network"

    def connect_network(self, network, container, aliases):
        pass

    def create(self, name, payload):
        self.created = payload
        return "container"

    def start(self, container):
        pass

    def wait(self, container, timeout):
        self.wait_timeout = timeout
        return 0

    def commit(self, container, repository, tag):
        self.images[f"{repository}:{tag}"] = "sha256:prepared"
        return "sha256:prepared"

    def remove(self, container):
        pass

    def disconnect_network(self, network, container):
        pass

    def remove_network(self, network):
        pass


class RetryingEngine(ImageEngine):
    def __init__(self, failure: str, failures: int = 1):
        super().__init__()
        self.failure = failure
        self.failures = failures
        self.environments = []
        self.removed = []

    def create(self, name, payload):
        self.environments.append(list(payload["Env"]))
        return name

    def wait(self, container, timeout):
        return 1 if len(self.environments) <= self.failures else 0

    def logs(self, container):
        raw = self.failure.encode()
        return bytes([2, 0, 0, 0]) + len(raw).to_bytes(4, "big") + raw

    def remove(self, container):
        self.removed.append(container)


def test_dependency_image_is_keyed_by_bundle_and_base_image(tmp_path: Path, monkeypatch):
    digest = "a" * 64
    root = tmp_path / "skill-cache" / digest / "sample"
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text("sample")
    (root / "requirements.txt").write_text("humanize==4.13.0")
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "test-workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")
    engine = ImageEngine()
    environments = SkillEnvironments(engine)
    assert environments.ready_image(digest) == environments.ready_image(digest)
    assert environments.status(digest) == "ready"
    assert engine.created["HostConfig"]["Mounts"][0]["ReadOnly"] is True
    assert engine.created["HostConfig"]["Mounts"][0]["VolumeOptions"]["Subpath"] == f"skill-cache/{digest}/sample"
    assert engine.created["HostConfig"]["NetworkMode"] == "network"
    assert engine.created["HostConfig"]["CapDrop"] == ["ALL"]
    assert engine.created["HostConfig"]["CapAdd"] == ["CHOWN", "DAC_OVERRIDE", "FOWNER", "SETUID", "SETGID"]
    assert "MOGO_SKILL_DEPENDENCY_STEP_TIMEOUT=480" in engine.created["Env"]
    assert 1790 <= engine.wait_timeout <= 1800


def test_dependency_build_timeouts_are_configurable_and_bounded(monkeypatch):
    monkeypatch.setenv("MOGO_SKILL_DEPENDENCY_STEP_TIMEOUT", "720")
    monkeypatch.setenv("MOGO_SKILL_DEPENDENCY_BUILD_TIMEOUT", "2400")
    assert SkillEnvironments._step_timeout() == 720
    assert SkillEnvironments._build_timeout() == 2400
    monkeypatch.setenv("MOGO_SKILL_DEPENDENCY_STEP_TIMEOUT", "99999")
    monkeypatch.setenv("MOGO_SKILL_DEPENDENCY_BUILD_TIMEOUT", "invalid")
    assert SkillEnvironments._step_timeout() == 1200
    assert SkillEnvironments._build_timeout() == 1800


def test_bundle_without_declarations_uses_base_image(tmp_path: Path, monkeypatch):
    digest = "b" * 64
    root = tmp_path / "skill-cache" / digest
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text("sample")
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "test-workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")
    engine = ImageEngine()
    environments = SkillEnvironments(engine)
    assert environments.ready_image(digest) == "base:latest"
    assert environments.status(digest) == "not_required"
    assert engine.created is None


def test_status_restarts_preparation_after_manager_restart(tmp_path: Path, monkeypatch):
    digest = "d" * 64
    root = tmp_path / "skill-cache" / digest
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text("sample")
    (root / "requirements.txt").write_text("humanize==4.13.0")
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "test-workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")
    environments = SkillEnvironments(ImageEngine())
    assert environments.status(digest) in {"preparing", "ready"}
    assert environments.ready_image(digest).startswith("movo-skill-deps:")


def test_pending_build_returns_bounded_retry_error(tmp_path: Path, monkeypatch):
    digest = "e" * 64
    root = tmp_path / "skill-cache" / digest
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text("sample")
    (root / "requirements.txt").write_text("humanize==4.13.0")
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "test-workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")
    environments = SkillEnvironments(ImageEngine())
    image = environments._image_name(digest)
    environments.pending[image] = Future()
    with pytest.raises(DependencyPreparationError, match="still preparing"):
        environments.ready_image(digest, timeout=0.01)


def test_build_error_is_reported_without_exposing_install_logs(tmp_path: Path, monkeypatch):
    digest = "c" * 64
    root = tmp_path / "skill-cache" / digest
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text("sample")
    (root / "package.json").write_text("{}")
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "test-workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")

    class FailingEngine(ImageEngine):
        def __init__(self):
            super().__init__()
            self.creates = 0

        def create(self, name, payload):
            self.creates += 1
            return super().create(name, payload)

        def wait(self, container, timeout):
            return 1

        def logs(self, container):
            return bytes([2, 0, 0, 0, 0, 0, 0, 11]) + b"secret-token"

    engine = FailingEngine()
    environments = SkillEnvironments(engine)
    with pytest.raises(DependencyPreparationError, match="check sandbox manager logs") as error:
        environments.ready_image(digest)
    assert "secret-token" not in str(error.value)
    assert environments.status(digest) == "failed"
    with pytest.raises(DependencyPreparationError):
        environments.ready_image(digest)
    assert engine.creates == 1
    assert environments.start(digest, retry_failed=True) in {"preparing", "failed"}
    with pytest.raises(DependencyPreparationError):
        environments.ready_image(digest)
    assert engine.creates == 2


@pytest.mark.parametrize("failure", ["pip timed out", "npm ERR! code ETIMEDOUT"])
def test_network_failure_retries_in_fresh_container(tmp_path: Path, monkeypatch, failure):
    digest = "f" * 64
    root = tmp_path / "skill-cache" / digest
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text("sample")
    (root / "requirements.txt").write_text("humanize==4.13.0")
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "test-workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")
    monkeypatch.setenv("MOGO_DEPENDENCY_MIRROR", "cn")
    engine = RetryingEngine(failure)
    image = SkillEnvironments(engine).ready_image(digest)
    assert image.startswith("movo-skill-deps:")
    assert len(engine.environments) == 2
    assert "MOGO_DEPENDENCY_SOURCE=cn" in engine.environments[0]
    assert "MOGO_DEPENDENCY_SOURCE=global" in engine.environments[1]
    assert len(engine.removed) == 2


def test_network_failure_after_both_sources_gets_one_bounded_extra_attempt(tmp_path: Path, monkeypatch):
    digest = "1" * 64
    root = tmp_path / "skill-cache" / digest
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text("sample")
    (root / "requirements.txt").write_text("humanize==4.13.0")
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "test-workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")
    monkeypatch.setenv("MOGO_DEPENDENCY_MIRROR", "cn")
    monkeypatch.setenv("MOGO_SKILL_DEPENDENCY_RETRIES", "1")
    engine = RetryingEngine("pip timed out", failures=2)
    assert SkillEnvironments(engine).ready_image(digest).startswith("movo-skill-deps:")
    assert len(engine.environments) == 3
    assert [next(value for value in env if value.startswith("MOGO_DEPENDENCY_SOURCE=")) for env in engine.environments] == [
        "MOGO_DEPENDENCY_SOURCE=cn", "MOGO_DEPENDENCY_SOURCE=global", "MOGO_DEPENDENCY_SOURCE=cn",
    ]


def test_non_network_failure_does_not_retry(tmp_path: Path, monkeypatch):
    digest = "2" * 64
    root = tmp_path / "skill-cache" / digest
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text("sample")
    (root / "requirements.txt").write_text("invalid-package")
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "test-workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")
    engine = RetryingEngine("No matching distribution found", failures=3)
    with pytest.raises(DependencyPreparationError):
        SkillEnvironments(engine).ready_image(digest)
    assert len(engine.environments) == 1


def test_package_error_does_not_switch_source(tmp_path: Path, monkeypatch):
    digest = "0" * 64
    root = tmp_path / "skill-cache" / digest
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text("sample")
    (root / "requirements.txt").write_text("missing==99")
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "test-workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")
    engine = RetryingEngine("No matching distribution found")
    with pytest.raises(DependencyPreparationError):
        SkillEnvironments(engine).ready_image(digest)
    assert len(engine.environments) == 1


def test_offline_package_volume_mounted_and_recorded(tmp_path: Path, monkeypatch):
    """062 FR-003/FR-004：准备容器挂共享包源卷，成功后写 kind=skill 记录。"""
    digest = "e" * 64
    bundle = tmp_path / "skill-cache" / digest / "sample"
    bundle.mkdir(parents=True)
    (bundle / "SKILL.md").write_text("sample")
    (bundle / "requirements.txt").write_text("humanize==4.13.0")
    offline_root = tmp_path / "offline-packages"
    for name in ("pip", "npm", "apt-archives", "apt-lists"):
        (offline_root / name).mkdir(parents=True, exist_ok=True)
    (offline_root / "pip" / "cached.whl").write_bytes(b"wheel")

    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "test-workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")
    monkeypatch.setenv("MOGO_OFFLINE_PACKAGE_VOLUME", "test-offline-packages")
    monkeypatch.setenv("MOGO_OFFLINE_PACKAGE_ROOT", str(offline_root))

    engine = ImageEngine()
    environments = SkillEnvironments(engine)
    image = environments.ready_image(digest)
    assert image is not None

    mounts = engine.created["HostConfig"]["Mounts"]
    assert any(m["Target"] == str(offline_root) and m["Source"] == "test-offline-packages" and not m["ReadOnly"] for m in mounts)
    env = engine.created["Env"]
    assert f"PIP_CACHE_DIR={offline_root}/pip" in env
    assert f"npm_config_cache={offline_root}/npm" in env
    assert "npm_config_logs_dir=/tmp/mogo-npm-logs" in env
    assert "NODE_OPTIONS=--use-system-ca" in env

    records = list((offline_root / "collections").glob("*.json"))
    assert len(records) == 1
    import json
    row = json.loads(records[0].read_text(encoding="utf-8"))
    assert row["kind"] == "skill"
    assert row["digest"] == digest
    assert row["baseImageId"] == "sha256:base"
    assert any("pip/cached.whl" in f for f in row["files"])


def test_offline_collection_skipped_when_no_volume(tmp_path: Path, monkeypatch):
    """无共享卷时不挂额外 mount、不写离线记录（向后兼容）。"""
    digest = "f" * 64
    bundle = tmp_path / "skill-cache" / digest / "sample"
    bundle.mkdir(parents=True)
    (bundle / "SKILL.md").write_text("sample")
    (bundle / "requirements.txt").write_text("humanize==4.13.0")
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("MOGO_SANDBOX_WORKSPACE_VOLUME", "test-workspaces")
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "base:latest")
    monkeypatch.delenv("MOGO_OFFLINE_PACKAGE_VOLUME", raising=False)

    engine = ImageEngine()
    SkillEnvironments(engine).ready_image(digest)
    mounts = engine.created["HostConfig"]["Mounts"]
    assert len(mounts) == 1
    assert not list((tmp_path / "offline-packages" / "collections").glob("*.json"))

