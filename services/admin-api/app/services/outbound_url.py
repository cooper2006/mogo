"""Outbound URL guard for bootstrap setup endpoints.

While setup is open these endpoints run without admin auth, so a supplied URL
must not target loopback, link-local, private or otherwise non-public hosts.
"""

from __future__ import annotations

import ipaddress
import os
import socket
import urllib.parse
import urllib.request
from urllib.parse import urlsplit


class OutboundURLBlocked(ValueError):
    pass


def _private_outbound_allowed() -> bool:
    if str(os.getenv("APP_ENV") or "").strip().lower() in {"prod", "production"}:
        return False
    return str(os.getenv("MOGO_ALLOW_PRIVATE_OUTBOUND") or "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def validate_public_http_url(url: str) -> str:
    value = str(url or "").strip()
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise OutboundURLBlocked("URL must be an absolute http(s) URL")
    if _private_outbound_allowed():
        return value
    try:
        infos = socket.getaddrinfo(
            parts.hostname,
            parts.port or (443 if parts.scheme == "https" else 80),
            type=socket.SOCK_STREAM,
        )
    except OSError:
        # Unresolvable hosts cannot be reached anyway; the request will fail.
        return value
    for info in infos:
        address = str(info[4][0])
        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise OutboundURLBlocked(f"Refusing outbound URL with unparseable host: {parts.hostname}") from exc
        mapped = getattr(ip, "ipv4_mapped", None)
        if mapped is not None:
            ip = mapped
        if not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise OutboundURLBlocked(f"Refusing outbound URL to non-public host: {parts.hostname}")
    return value


class _PublicRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        validate_public_http_url(target)
        return super().redirect_request(req, fp, code, msg, headers, target)


def open_public_url(request: urllib.request.Request, *, timeout: float, context=None):
    """Open an outbound request, validating the initial URL and every redirect target."""
    validate_public_http_url(request.full_url)
    handlers = [_PublicRedirectHandler()]
    if context is not None:
        handlers.insert(0, urllib.request.HTTPSHandler(context=context))
    opener = urllib.request.build_opener(*handlers)
    return opener.open(request, timeout=timeout)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise OutboundURLBlocked("Refusing to follow unexpected redirect")


def open_no_redirect_url(request: urllib.request.Request, *, timeout: float, context=None):
    """Open an internal/credentialed request without following redirects."""
    handlers = [_NoRedirectHandler()]
    if context is not None:
        handlers.insert(0, urllib.request.HTTPSHandler(context=context))
    opener = urllib.request.build_opener(*handlers)
    return opener.open(request, timeout=timeout)
