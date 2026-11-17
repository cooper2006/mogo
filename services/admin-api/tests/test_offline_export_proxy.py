"""062 FR-002: 离线包导出代理必须透传下游业务 4xx，仅连接级错误归 503。"""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi import HTTPException

from app.api.routes import offline_packages


class _FakeResponse:
    def __init__(self, status_code: int, body: bytes = b"") -> None:
        self.status_code = status_code
        self._body = body
        self.content = body

    def read(self) -> None:
        return None

    def json(self):
        return json.loads(self._body)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "error", request=httpx.Request("GET", "http://x"), response=httpx.Response(self.status_code)
            )

    def iter_bytes(self):
        yield b"PK\x03\x04fake-zip"


class _FakeStream:
    def __init__(self, response: _FakeResponse) -> None:
        self._response = response
        self.exited = False

    def __enter__(self) -> _FakeResponse:
        return self._response

    def __exit__(self, *args) -> None:
        self.exited = True


class _FakeClient:
    def __init__(self, response: _FakeResponse) -> None:
        self._stream = _FakeStream(response)
        self.closed = False

    def stream(self, *args, **kwargs):
        return self._stream

    def close(self) -> None:
        self.closed = True


def _patch(monkeypatch, response: _FakeResponse) -> _FakeClient:
    monkeypatch.setattr(offline_packages, "_connection", lambda: ("http://sandbox-manager:8300", {"Authorization": "Bearer t"}))
    client = _FakeClient(response)
    monkeypatch.setattr(offline_packages.httpx, "Client", lambda *a, **k: client)
    return client


def test_export_proxies_downstream_400_with_detail(monkeypatch) -> None:
    body = json.dumps({"detail": "Invalid preparation record selection"}).encode()
    client = _patch(monkeypatch, _FakeResponse(400, body))
    with pytest.raises(HTTPException) as error:
        offline_packages.export(records="bad", _={"tenant_id": "t"})
    assert error.value.status_code == 400
    assert error.value.detail == "Invalid preparation record selection"
    assert client.closed is True


def test_export_proxies_downstream_404_generic_detail(monkeypatch) -> None:
    client = _patch(monkeypatch, _FakeResponse(404, b"not json"))
    with pytest.raises(HTTPException) as error:
        offline_packages.export(records="", _={"tenant_id": "t"})
    assert error.value.status_code == 404
    assert error.value.detail == "offline_package_export_rejected"


def test_export_connection_error_is_503(monkeypatch) -> None:
    monkeypatch.setattr(offline_packages, "_connection", lambda: ("http://sandbox-manager:8300", {}))
    monkeypatch.setattr(offline_packages.httpx, "Client", lambda *a, **k: _BrokenClient())
    with pytest.raises(HTTPException) as error:
        offline_packages.export(records="", _={"tenant_id": "t"})
    assert error.value.status_code == 503
    assert error.value.detail == "offline_package_store_unavailable"


class _BrokenClient:
    """ httpx.Client.stream() 返回上下文管理器，连接错误在 __enter__ 时抛出。"""

    def stream(self, *args, **kwargs):
        return self

    def __enter__(self):
        raise httpx.ConnectError("refused")

    def __exit__(self, *args) -> None:
        pass

    def close(self) -> None:
        pass
