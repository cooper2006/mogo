"""Round 23 audit regression tests for bounded sandbox-manager resources."""

from __future__ import annotations

from concurrent.futures import Future

from app import docker_engine, offline_collections, skill_environments


class _FakeClient:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def test_docker_engine_context_manager_closes_client(monkeypatch):
    fake = _FakeClient()
    monkeypatch.setattr(docker_engine.httpx, "Client", lambda *args, **kwargs: fake)
    with docker_engine.DockerEngine() as engine:
        assert engine.client is fake
        assert not fake.closed
    assert fake.closed


def test_docker_engine_close_is_idempotent(monkeypatch):
    fake = _FakeClient()
    monkeypatch.setattr(docker_engine.httpx, "Client", lambda *args, **kwargs: fake)
    engine = docker_engine.DockerEngine()
    engine.close()
    engine.close()
    assert fake.closed


def test_skill_environments_pending_evicts_done_future_first(monkeypatch):
    monkeypatch.setattr(skill_environments, "MAX_PENDING_IMAGES", 2)
    env = skill_environments.SkillEnvironments.__new__(skill_environments.SkillEnvironments)
    env.pending = {}
    done = Future()
    done.set_result("ok")
    env._remember_pending("image-1", done)
    env._remember_pending("image-2", Future())
    env._remember_pending("image-3", Future())
    assert len(env.pending) == 2
    assert "image-1" not in env.pending
    assert "image-2" in env.pending
    assert "image-3" in env.pending


def test_skill_environments_pending_evicts_oldest_when_none_done(monkeypatch):
    monkeypatch.setattr(skill_environments, "MAX_PENDING_IMAGES", 2)
    env = skill_environments.SkillEnvironments.__new__(skill_environments.SkillEnvironments)
    env.pending = {}
    env._remember_pending("image-1", Future())
    env._remember_pending("image-2", Future())
    env._remember_pending("image-3", Future())
    assert len(env.pending) == 2
    assert "image-1" not in env.pending


def test_offline_collections_skips_oversized_declaration(monkeypatch, tmp_path):
    monkeypatch.setattr(offline_collections, "MAX_COLLECTION_FILE_BYTES", 4)
    oversized = tmp_path / "requirements.txt"
    with oversized.open("wb") as handle:
        handle.truncate(5)
    assert offline_collections.description(tmp_path)["pip"] == []


def test_offline_collections_reads_normal_declaration(tmp_path):
    (tmp_path / "requirements.txt").write_text("requests==2.31.0\n", encoding="utf-8")
    assert offline_collections.description(tmp_path)["pip"] == ["requests==2.31.0"]


def test_read_collection_text_respects_explicit_limit(tmp_path):
    path = tmp_path / "package-lock.json"
    path.write_text("{}", encoding="utf-8")
    assert offline_collections._read_collection_text(path, 1) is None
    assert offline_collections._read_collection_text(path, 2) == "{}"