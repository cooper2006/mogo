from __future__ import annotations

import httpx
import pytest

from app.docker_engine import DockerEngine


def http_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", "http://docker/test")
    return httpx.HTTPStatusError("Docker request failed", request=request, response=httpx.Response(status, request=request))


def test_disconnect_accepts_missing_network_after_docker_500() -> None:
    # 现行实现（f27085b6 起）以 POST /networks/{id}/disconnect 的结果为准：
    # 网络已不存在（404）或拒绝操作（403）时容忍，不再对网络做二次复查；
    # 其它 5xx 仍透传。见 disconnect_network 实现注释。
    engine = DockerEngine.__new__(DockerEngine)
    calls = []

    def request(method, path, **kwargs):
        calls.append((method, path))
        raise http_error(404)

    engine.request = request
    engine.disconnect_network("network", "proxy")
    assert calls == [("POST", "/networks/network/disconnect")]


def test_disconnect_preserves_error_when_docker_returns_5xx() -> None:
    engine = DockerEngine.__new__(DockerEngine)

    def request(method, path, **kwargs):
        raise http_error(500)

    engine.request = request
    with pytest.raises(httpx.HTTPStatusError):
        engine.disconnect_network("network", "proxy")
