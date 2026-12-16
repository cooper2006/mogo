"""Round 20: pagination depth caps, bounded in-memory ledgers and perf endpoint cardinality."""

from __future__ import annotations

import asyncio
import inspect

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.a2a.protocol import TaskLifecycle
from app.api.endpoints import sessions, token_usage
from app.common.perf_kpi import PerfMiddleware, RequestKPIStore
from app.enterprise_capabilities.tools.egress_guard import EgressGuard
from app.infrastructure.observability.kpi_store import RuntimeKPIStore
from app.memory import sediment
from app.utils.uploads import read_upload_with_limit


def _query_le(func, name: str):
    default = inspect.signature(func).parameters[name].default
    for meta in getattr(default, "metadata", []):
        le = getattr(meta, "le", None)
        if le is not None:
            return le
    return None


def test_session_pagination_offsets_are_bounded() -> None:
    assert _query_le(sessions.list_sessions, "offset") == sessions.MAX_SESSION_LIST_OFFSET
    assert _query_le(sessions.search_sessions, "offset") == sessions.MAX_SESSION_SEARCH_OFFSET
    assert _query_le(token_usage.list_token_usage, "offset") == token_usage.MAX_TOKEN_USAGE_OFFSET
    assert sessions.MAX_SESSION_SEARCH_OFFSET < sessions.MAX_SESSION_LIST_OFFSET


class _FakeUpload:
    def __init__(self, payload: bytes = b"data") -> None:
        self._payload = payload

    async def read(self, _size: int = -1) -> bytes:
        data, self._payload = self._payload, b""
        return data


def test_upload_read_rejects_nonpositive_limit() -> None:
    with pytest.raises(HTTPException) as exc:
        asyncio.run(read_upload_with_limit(_FakeUpload(), max_bytes=0, label="Avatar"))
    assert exc.value.status_code == 413


def test_sediment_ledger_is_bounded(monkeypatch) -> None:
    monkeypatch.setattr(sediment, "SEDIMENTED_MAX_ENTRIES", 3)
    sediment.reset_sedimentation_ledger()
    for index in range(5):
        assert sediment.mark_sedimented(f"session-{index}") is True
    assert len(sediment._SEDIMENTED) == 3
    assert "session-0" not in sediment._SEDIMENTED
    assert "session-4" in sediment._SEDIMENTED
    assert sediment.mark_sedimented("session-4") is False
    sediment.reset_sedimentation_ledger()


def test_egress_guard_cache_is_bounded() -> None:
    async def loader(_tenant_id: str):
        return []

    async def sink(_document: dict) -> None:
        return None

    guard = EgressGuard(loader, sink, timeout_ms=500, ttl=60.0, max_cache_entries=2)

    async def scenario() -> None:
        for tenant in ("t1", "t2", "t3"):
            await guard.check(url="https://example.com/", tenant_id=tenant)

    asyncio.run(scenario())
    assert len(guard._cache) == 2
    assert "t1" not in guard._cache


def test_task_lifecycle_is_bounded() -> None:
    lifecycle = TaskLifecycle(max_tasks=2)
    lifecycle.submit("task-1", tenant_id="t1", payload={"a": 1})
    lifecycle.submit("task-2", tenant_id="t1", payload={"a": 2})
    lifecycle.submit("task-3", tenant_id="t1", payload={"a": 3})
    assert len(lifecycle._tasks) == 2
    assert lifecycle.get("task-1", tenant_id="t1") is None
    assert lifecycle.get("task-3", tenant_id="t1") is not None
    assert "task-1" not in lifecycle._by_task_id
    assert len(lifecycle._by_task_id) == 2


async def _leave(store, endpoints) -> None:
    for endpoint in endpoints:
        await store.leave_request(endpoint, "GET", 1.0, status=200)


def test_request_kpi_store_endpoint_keys_are_bounded() -> None:
    store = RequestKPIStore(max_endpoint_keys=2)
    asyncio.run(_leave(store, ["/a", "/b", "/c"]))
    assert len(store._latency_buckets) == 2
    assert "/a|GET" in store._latency_buckets
    assert "/c|GET" not in store._latency_buckets


def test_runtime_kpi_store_endpoint_keys_are_bounded() -> None:
    store = RuntimeKPIStore()
    store._max_endpoint_keys = 2
    asyncio.run(_leave(store, ["/a", "/b", "/c"]))
    assert len(store._latency_buckets) == 2
    assert "/c|GET" not in store._latency_buckets


def test_perf_middleware_uses_route_template_for_dynamic_paths() -> None:
    from fastapi import FastAPI

    app = FastAPI()

    @app.get("/api/v1/sessions/{session_id}")
    async def get_session(session_id: str) -> dict:
        return {"id": session_id}

    store = RequestKPIStore()
    app.add_middleware(PerfMiddleware, store=store)
    client = TestClient(app)
    assert client.get("/api/v1/sessions/a").status_code == 200
    assert client.get("/api/v1/sessions/b").status_code == 200
    assert list(store._latency_buckets) == ["/sessions/{session_id}|GET"]
