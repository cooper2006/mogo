"""Round 23 audit regression tests for the egress proxy idle timeout."""

from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    "sandbox_proxy_round23", Path(__file__).with_name("proxy.py")
)
assert spec and spec.loader
proxy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proxy)


class _FakeWriter:
    def __init__(self):
        self.chunks: list[bytes] = []
        self.eof = False

    def write(self, data: bytes) -> None:
        self.chunks.append(data)

    async def drain(self) -> None:
        return None

    def write_eof(self) -> None:
        self.eof = True


def test_pipe_stops_after_idle_timeout(monkeypatch):
    monkeypatch.setattr(proxy, "PIPE_IDLE_TIMEOUT", 0.01)

    async def scenario():
        reader = asyncio.StreamReader()
        writer = _FakeWriter()
        await asyncio.wait_for(proxy._pipe(reader, writer), timeout=1.0)
        return writer

    writer = asyncio.run(scenario())
    assert writer.chunks == []
    assert writer.eof


def test_pipe_forwards_data_until_eof(monkeypatch):
    monkeypatch.setattr(proxy, "PIPE_IDLE_TIMEOUT", 1)

    async def scenario():
        reader = asyncio.StreamReader()
        reader.feed_data(b"hello")
        reader.feed_eof()
        writer = _FakeWriter()
        await asyncio.wait_for(proxy._pipe(reader, writer), timeout=1.0)
        return writer

    writer = asyncio.run(scenario())
    assert writer.chunks == [b"hello"]
    assert writer.eof
