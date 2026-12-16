"""Regression tests for bounded Docker output capture in sandbox-manager."""

from __future__ import annotations

from app import docker_engine
from app.docker_engine import (
    MAX_CAPTURED_OUTPUT_BYTES,
    _read_bounded_log_stream,
    split_docker_logs,
)


def _frame(payload: bytes, stream: int = 1) -> bytes:
    return bytes([stream, 0, 0, 0]) + len(payload).to_bytes(4, "big") + payload


class _Response:
    def __init__(self, chunks, payload=None):
        self.chunks = chunks
        self.payload = payload or {}

    def iter_bytes(self):
        return iter(self.chunks)

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload

    @property
    def content(self):
        raise AssertionError("response.content must not be buffered")


class _StreamContext:
    def __init__(self, response):
        self.response = response

    def __enter__(self):
        return self.response

    def __exit__(self, *args):
        return False


class _FakeClient:
    def __init__(self, frames: bytes):
        self.frames = frames
        self.stream_calls = []

    def close(self):
        return None

    def request(self, method, path, **kwargs):
        if path.endswith("/exec"):
            return _Response([], {"Id": "exec-1"})
        if path.endswith("/json"):
            return _Response([], {"ExitCode": 0})
        raise AssertionError("unexpected request: " + path)

    def stream(self, method, path, **kwargs):
        self.stream_calls.append((method, path))
        return _StreamContext(_Response([self.frames]))


def _engine_with(monkeypatch, frames: bytes):
    fake = _FakeClient(frames)
    monkeypatch.setattr(docker_engine.httpx, "Client", lambda *args, **kwargs: fake)
    return docker_engine.DockerEngine(), fake


def test_bounded_stream_keeps_only_complete_frames_within_limit():
    limit = 64
    raw = _frame(b"a" * 40) + _frame(b"b" * 40)
    chunks = [raw[:30], raw[30:70], raw[70:]]
    result = _read_bounded_log_stream(_Response(chunks), limit)
    assert result == _frame(b"a" * 40)
    stdout, stderr = split_docker_logs(result)
    assert stdout == b"a" * 40
    assert stderr == b""


def test_oversized_single_frame_is_dropped():
    raw = _frame(b"x" * 1000)
    chunks = [raw[:50], raw[50:100], raw[100:]]
    assert _read_bounded_log_stream(_Response(chunks), 64) == b""


def test_execute_caps_output_and_uses_stream(monkeypatch):
    frames = b"".join(_frame(b"x" * (1024 * 1024)) for _ in range(8))
    engine, fake = _engine_with(monkeypatch, frames)
    code, stdout, stderr = engine.execute("c1", ["python", "x.py"], 70)
    assert code == 0
    assert len(stdout) + len(stderr) <= MAX_CAPTURED_OUTPUT_BYTES
    assert len(stdout) == 3 * 1024 * 1024
    assert stderr == b""
    assert fake.stream_calls == [("POST", "/exec/exec-1/start")]


def test_logs_and_recent_logs_are_bounded(monkeypatch):
    frames = b"".join(_frame(b"y" * (1024 * 1024)) for _ in range(8))
    engine, fake = _engine_with(monkeypatch, frames)
    logs = engine.logs("c1")
    recent = engine.recent_logs("c1", lines=5)
    assert len(logs) <= MAX_CAPTURED_OUTPUT_BYTES
    assert len(recent) <= MAX_CAPTURED_OUTPUT_BYTES
    assert split_docker_logs(logs)[0] == b"y" * (3 * 1024 * 1024)
    assert [path for _, path in fake.stream_calls] == [
        "/containers/c1/logs",
        "/containers/c1/logs",
    ]
