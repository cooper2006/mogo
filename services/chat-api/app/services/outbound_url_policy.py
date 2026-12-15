"""Shared SSRF guards for all chat-api outbound HTTP/MCP calls.

SEC-20261214-05: external tool configuration and test inputs are
user-controlled. Every outbound request therefore resolves DNS once, pins the
connection to an already-approved address, revalidates every redirect hop, and
bounds the response body before it is parsed or returned to the model.
"""

from __future__ import annotations

import ipaddress
import os
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

MAX_OUTBOUND_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_OUTBOUND_REDIRECTS = 5
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}
_ALLOW_PRIVATE_FLAG = "MOGO_ALLOW_PRIVATE_OUTBOUND"
_SENSITIVE_REQUEST_HEADERS = frozenset(
    {
        "authorization",
        "proxy-authorization",
        "cookie",
        "x-api-key",
        "api-key",
    }
)


class OutboundURLPolicyError(ValueError):
    """Raised when an outbound URL or redirect target is not allowed."""


@dataclass(frozen=True)
class OutboundTarget:
    """Validated URL plus the address actually used for the connection."""

    original_url: str
    request_url: str
    host_header: str
    sni_hostname: str | None = None


def _is_production() -> bool:
    production = {"prod", "production"}
    env_value = str(os.getenv("APP_ENV") or "").strip().lower()
    if env_value:
        return env_value in production
    # compose 未注入 APP_ENV 时仍以配置单例兜底，避免生产误开私网豁免。
    try:
        from app.core.config import settings

        return str(getattr(settings, "APP_ENV", "") or "").strip().lower() in production
    except Exception:
        return False


def private_outbound_allowed() -> bool:
    """Development-only escape hatch for loopback integration tests."""
    if _is_production():
        return False
    return str(os.getenv(_ALLOW_PRIVATE_FLAG) or "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _disallowed_address(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:  # fail-open-exempt: True means disallowed here; unparseable hosts are blocked
        return True
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _default_port(scheme: str) -> int:
    return 443 if scheme.lower() == "https" else 80


def _host_header(hostname: str, port: int, scheme: str) -> str:
    host = f"[{hostname}]" if ":" in hostname else hostname
    return host if port == _default_port(scheme) else f"{host}:{port}"


def _parse_outbound_url(url: str):
    text = str(url or "").strip()
    if not text:
        raise OutboundURLPolicyError("出站地址不能为空")
    try:
        parts = urlsplit(text)
    except ValueError as exc:
        raise OutboundURLPolicyError("出站地址格式无效") from exc
    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"}:
        raise OutboundURLPolicyError("仅允许 http/https 出站地址")
    if parts.username or parts.password:
        raise OutboundURLPolicyError("出站地址不得包含用户名或密码")
    hostname = parts.hostname
    if not hostname:
        raise OutboundURLPolicyError("出站地址缺少主机名")
    try:
        port = parts.port or _default_port(scheme)
    except ValueError as exc:
        raise OutboundURLPolicyError("出站地址端口无效") from exc

    lowered = hostname.strip("[]").lower()
    if lowered in {"metadata", "metadata.google.internal", "instance-data"}:
        raise OutboundURLPolicyError("禁止访问云元数据地址")
    try:
        literal_ip = ipaddress.ip_address(lowered)
    except ValueError:
        literal_ip = None
    allow_private = private_outbound_allowed()
    if literal_ip is not None:
        mapped = getattr(literal_ip, "ipv4_mapped", None)
        literal_ip = mapped or literal_ip
        if not allow_private and _disallowed_address(str(literal_ip)):
            raise OutboundURLPolicyError("禁止访问私网、环回或链路本地地址")
    return text, parts, scheme, hostname, port, literal_ip, allow_private


def _prepare_outbound_target(url: str) -> OutboundTarget:
    """Validate a URL and return the exact address the client should dial.

    DNS is resolved exactly once here. The returned URL uses the approved IP
    literal as its authority so httpx/httpcore cannot resolve the hostname
    again (DNS rebinding); the original hostname is preserved in Host and SNI.
    """
    text, parts, scheme, hostname, port, literal_ip, allow_private = _parse_outbound_url(url)
    host_header = _host_header(hostname, port, scheme)
    sni_hostname = hostname if scheme == "https" and literal_ip is None else None

    if allow_private or literal_ip is not None:
        return OutboundTarget(
            original_url=text,
            request_url=text,
            host_header=host_header,
            sni_hostname=sni_hostname,
        )

    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise OutboundURLPolicyError("出站地址解析失败") from exc
    if not infos:
        raise OutboundURLPolicyError("出站地址解析失败")

    pinned_ip = ""
    for info in infos:
        address = str(info[4][0])
        if _disallowed_address(address):
            raise OutboundURLPolicyError("禁止访问私网、环回或链路本地地址")
        if not pinned_ip:
            pinned_ip = address

    host_part = f"[{pinned_ip}]" if ":" in pinned_ip else pinned_ip
    request_url = urlunsplit(
        (scheme, f"{host_part}:{port}", parts.path, parts.query, parts.fragment)
    )
    return OutboundTarget(
        original_url=text,
        request_url=request_url,
        host_header=host_header,
        sni_hostname=sni_hostname,
    )


def validate_outbound_url(url: str) -> str:
    """Validate one outbound URL. Returns the original URL unchanged."""
    return _prepare_outbound_target(url).original_url


def _origin(url: str) -> tuple[str, str, int]:
    parts = urlsplit(url)
    scheme = (parts.scheme or "").lower()
    return scheme, (parts.hostname or "").lower(), parts.port or _default_port(scheme)


def _rewrite_method_for_redirect(method: str, status_code: int) -> str:
    if status_code == 303 and method.upper() not in {"GET", "HEAD"}:
        return "GET"
    return method


def _strip_cross_origin_credentials(request_kwargs: dict) -> dict:
    """Never forward credentials or a request body to a different origin."""
    cleaned = dict(request_kwargs)
    headers = httpx.Headers(cleaned.get("headers"))
    for name in _SENSITIVE_REQUEST_HEADERS:
        if name in headers:
            del headers[name]
    cleaned["headers"] = headers
    # Disable client-level auth and cookies on the redirect target as well.
    cleaned["auth"] = None
    cleaned["cookies"] = httpx.Cookies()
    for key in ("json", "data", "content"):
        cleaned.pop(key, None)
    return cleaned


def _stream_call_kwargs(target: OutboundTarget, request_kwargs: dict) -> dict:
    call_kwargs = dict(request_kwargs)
    call_kwargs.pop("follow_redirects", None)
    headers = httpx.Headers(call_kwargs.get("headers"))
    headers["Host"] = target.host_header
    call_kwargs["headers"] = headers
    extensions = dict(call_kwargs.get("extensions") or {})
    if target.sni_hostname:
        extensions["sni_hostname"] = target.sni_hostname
    if extensions:
        call_kwargs["extensions"] = extensions
    else:
        call_kwargs.pop("extensions", None)
    return call_kwargs


def _redirect_step(response, target: OutboundTarget, current_method: str, request_kwargs: dict):
    location = response.headers.get("location")
    if response.status_code not in _REDIRECT_STATUSES or not location:
        return None
    next_url = urljoin(target.original_url, location)
    next_target = _prepare_outbound_target(next_url)
    if _origin(next_target.original_url) != _origin(target.original_url):
        request_kwargs = _strip_cross_origin_credentials(request_kwargs)
    current_method = _rewrite_method_for_redirect(current_method, response.status_code)
    if current_method in {"GET", "HEAD"}:
        for key in ("json", "data", "content"):
            request_kwargs.pop(key, None)
    return next_target, current_method, request_kwargs


async def request_with_outbound_policy(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    max_bytes: int = MAX_OUTBOUND_RESPONSE_BYTES,
    max_redirects: int = MAX_OUTBOUND_REDIRECTS,
    **kwargs,
) -> httpx.Response:
    """Perform a bounded request with per-hop SSRF validation.

    Redirects are followed manually so every `Location` target receives the
    same DNS/address checks as the original URL, and the connection is pinned
    to the validated IP. The returned response has its body fully materialized
    and size-checked, so callers can safely use `.json()` / `.text` as before.
    """
    target = _prepare_outbound_target(url)
    current_method = str(method or "GET").strip().upper()
    request_kwargs = dict(kwargs)

    for _ in range(max_redirects + 1):
        call_kwargs = _stream_call_kwargs(target, request_kwargs)
        async with client.stream(
            current_method,
            target.request_url,
            follow_redirects=False,
            **call_kwargs,
        ) as response:
            redirect = _redirect_step(response, target, current_method, request_kwargs)
            if redirect is not None:
                target, current_method, request_kwargs = redirect
                continue

            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    raise OutboundURLPolicyError(
                        f"出站响应超过 {max_bytes} 字节上限"
                    )
                chunks.append(chunk)
            return httpx.Response(
                response.status_code,
                headers=response.headers,
                content=b"".join(chunks),
                request=response.request,
            )

    raise OutboundURLPolicyError("出站重定向次数超过上限")


def request_with_outbound_policy_sync(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    max_bytes: int = MAX_OUTBOUND_RESPONSE_BYTES,
    max_redirects: int = MAX_OUTBOUND_REDIRECTS,
    **kwargs,
) -> httpx.Response:
    """Synchronous twin of ``request_with_outbound_policy``."""
    target = _prepare_outbound_target(url)
    current_method = str(method or "GET").strip().upper()
    request_kwargs = dict(kwargs)

    for _ in range(max_redirects + 1):
        call_kwargs = _stream_call_kwargs(target, request_kwargs)
        with client.stream(
            current_method,
            target.request_url,
            follow_redirects=False,
            **call_kwargs,
        ) as response:
            redirect = _redirect_step(response, target, current_method, request_kwargs)
            if redirect is not None:
                target, current_method, request_kwargs = redirect
                continue

            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    raise OutboundURLPolicyError(
                        f"出站响应超过 {max_bytes} 字节上限"
                    )
                chunks.append(chunk)
            return httpx.Response(
                response.status_code,
                headers=response.headers,
                content=b"".join(chunks),
                request=response.request,
            )

    raise OutboundURLPolicyError("出站重定向次数超过上限")
