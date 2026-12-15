import asyncio
import socket

import httpx
import pytest

from app.services.external_tools import ExternalToolService
from app.services.outbound_url_policy import (
    OutboundURLPolicyError,
    request_with_outbound_policy,
    validate_outbound_url,
)


@pytest.fixture(autouse=True)
def _clean_policy_env(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("MOGO_ALLOW_PRIVATE_OUTBOUND", raising=False)
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))
        ],
    )


def test_validate_outbound_url_rejects_unsafe_targets():
    assert validate_outbound_url("https://example.test/path") == "https://example.test/path"
    for url in (
        "http://127.0.0.1:8080/admin",
        "http://[::1]:8080/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://user:pass@example.test/path",
        "file:///etc/passwd",
        "gopher://127.0.0.1:70/",
    ):
        with pytest.raises(OutboundURLPolicyError):
            validate_outbound_url(url)


def test_production_ignores_private_outbound_escape_hatch(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("MOGO_ALLOW_PRIVATE_OUTBOUND", "1")
    with pytest.raises(OutboundURLPolicyError):
        validate_outbound_url("http://127.0.0.1:8080/admin")


def test_redirect_to_private_address_is_rejected():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/start":
            return httpx.Response(
                302,
                headers={"Location": "http://127.0.0.1:8080/admin"},
            )
        raise AssertionError("private redirect target must never be requested")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await request_with_outbound_policy(
                client, "GET", "https://example.test/start"
            )

    with pytest.raises(OutboundURLPolicyError):
        asyncio.run(run())


def test_response_body_size_is_bounded():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 2048)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await request_with_outbound_policy(
                client,
                "GET",
                "https://example.test/large",
                max_bytes=1024,
            )

    with pytest.raises(OutboundURLPolicyError, match="字节上限"):
        asyncio.run(run())


def test_http_tool_direct_call_rejects_loopback_without_escape_hatch():
    with pytest.raises(OutboundURLPolicyError):
        asyncio.run(
            ExternalToolService()._test_http_direct(
                {"method": "GET", "url": "http://127.0.0.1:9/admin"}
            )
        )
def test_request_pins_single_dns_answer_and_preserves_host(monkeypatch):
    """第二次 DNS 若解析到私网也必须不再发生：连接只使用首次批准的地址。"""
    calls = {"count": 0}

    def fake_getaddrinfo(host, port, **kwargs):
        calls["count"] += 1
        address = "93.184.216.34" if calls["count"] == 1 else "127.0.0.1"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["host"] = request.headers.get("host")
        seen["sni"] = request.extensions.get("sni_hostname")
        return httpx.Response(200, json={"ok": True})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await request_with_outbound_policy(
                client, "GET", "https://example.test/pin"
            )

    response = asyncio.run(run())
    assert response.status_code == 200
    assert calls["count"] == 1
    assert str(seen["url"]).startswith("https://93.184.216.34")
    assert seen["host"] == "example.test"
    assert seen["sni"] == "example.test"


def test_cross_origin_redirect_drops_credentials_and_body():
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(
            {
                "path": request.url.path,
                "authorization": request.headers.get("authorization"),
                "api_key": request.headers.get("x-api-key"),
                "cookie": request.headers.get("cookie"),
                "body": request.content,
            }
        )
        if request.url.path == "/start":
            return httpx.Response(
                302, headers={"Location": "https://other.test/finish"}
            )
        return httpx.Response(200, json={"ok": True})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await request_with_outbound_policy(
                client,
                "POST",
                "https://example.test/start",
                headers={
                    "Authorization": "Bearer secret",
                    "X-API-Key": "key",
                    "Cookie": "sid=1",
                },
                json={"payload": "secret"},
            )

    asyncio.run(run())
    assert len(seen) == 2
    assert seen[0]["authorization"] == "Bearer secret"
    assert seen[0]["api_key"] == "key"
    assert seen[0]["cookie"] == "sid=1"
    assert seen[1]["path"] == "/finish"
    assert seen[1]["authorization"] is None
    assert seen[1]["api_key"] is None
    assert seen[1]["cookie"] is None
    assert seen[1]["body"] == b""


def test_sync_policy_bounds_response_and_blocks_private():
    from app.services.outbound_url_policy import request_with_outbound_policy_sync

    with pytest.raises(OutboundURLPolicyError):
        with httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200))) as client:
            request_with_outbound_policy_sync(client, "GET", "http://127.0.0.1:9/x")
    with pytest.raises(OutboundURLPolicyError, match="字节上限"):
        with httpx.Client(
            transport=httpx.MockTransport(lambda _r: httpx.Response(200, content=b"x" * 2048))
        ) as client:
            request_with_outbound_policy_sync(
                client, "GET", "https://example.test/x", max_bytes=1024
            )
