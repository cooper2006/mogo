"""Control-plane runtime mode resolution: fail-closed and monotone cache."""

from __future__ import annotations

import asyncio

import httpx

from app.execution_isolation import runtime_policy

_REAL_ASYNC_CLIENT = httpx.AsyncClient


def _stub(monkeypatch, handler, *, url: str = "http://manager", token: str = "t" * 64) -> None:
    monkeypatch.setenv("MOGO_SANDBOX_MANAGER_URL", url)
    monkeypatch.setenv("MOGO_SANDBOX_MANAGER_TOKEN", token)
    monkeypatch.setattr(
        runtime_policy.httpx, "AsyncClient",
        lambda **kwargs: _REAL_ASYNC_CLIENT(transport=httpx.MockTransport(handler), **kwargs),
    )


def test_missing_configuration_fails_closed(monkeypatch):
    monkeypatch.delenv("MOGO_SANDBOX_MANAGER_URL", raising=False)
    monkeypatch.delenv("MOGO_SANDBOX_MANAGER_TOKEN", raising=False)
    assert asyncio.run(runtime_policy.uses_on_demand_runtime()) is False


def test_on_demand_observed_and_cached(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request.url.path)
        assert request.headers["Authorization"] == f"Bearer {'t' * 64}"
        return httpx.Response(200, json={"runtime_mode": "on_demand"})

    _stub(monkeypatch, handler)
    runtime_policy._confirmed.clear()
    assert asyncio.run(runtime_policy.uses_on_demand_runtime()) is True
    assert asyncio.run(runtime_policy.uses_on_demand_runtime()) is True
    assert len(calls) == 2  # 每次 turn 都查控制面；单调缓存只防止失败撤销已确认的 opt-in


def test_failed_refresh_never_revokes_confirmed_on_demand(monkeypatch):
    state = {"count": 0}

    def handler(request):
        state["count"] += 1
        if state["count"] == 1:
            return httpx.Response(200, json={"runtime_mode": "on_demand"})
        return httpx.Response(503, json={"detail": "down"})

    _stub(monkeypatch, handler)
    runtime_policy._confirmed.clear()
    assert asyncio.run(runtime_policy.uses_on_demand_runtime()) is True
    assert asyncio.run(runtime_policy.uses_on_demand_runtime()) is True


def test_unknown_and_off_modes_fail_closed(monkeypatch):
    for mode in ("off", "forced", "bogus", None, 7):
        _stub(monkeypatch, lambda request, mode=mode: httpx.Response(200, json={"runtime_mode": mode}))
        runtime_policy._confirmed.clear()
        assert asyncio.run(runtime_policy.uses_on_demand_runtime()) is False, mode


def test_transport_error_and_bad_json_fail_closed(monkeypatch):
    def failing(request):
        raise httpx.ConnectError("unreachable")

    _stub(monkeypatch, failing)
    runtime_policy._confirmed.clear()
    assert asyncio.run(runtime_policy.uses_on_demand_runtime()) is False
    _stub(monkeypatch, lambda request: httpx.Response(200, text="not-json"))
    assert asyncio.run(runtime_policy.uses_on_demand_runtime()) is False
