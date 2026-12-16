"""Block headless Chromium renderers from reaching non-public network hosts."""
from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit


def is_public_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    return bool(ip.is_global and not (
        ip.is_multicast or ip.is_reserved or ip.is_private
        or ip.is_loopback or ip.is_link_local or ip.is_unspecified
    ))


async def _public_host(host: str, port: int) -> bool:
    try:
        records = await asyncio.wait_for(
            asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM),
            timeout=5,
        )
    except Exception:
        return False
    return bool(records) and all(is_public_ip(record[4][0]) for record in records)


async def install_route_guard(page) -> None:
    async def _guard(route) -> None:
        url = urlsplit(route.request.url)
        if url.scheme in {"data", "blob", "about"}:
            await route.continue_()
            return
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username
            or url.password
        ):
            await route.abort()
            return
        port = url.port or (443 if url.scheme == "https" else 80)
        if not await _public_host(url.hostname, port):
            await route.abort()
            return
        await route.continue_()

    await page.route("**/*", _guard)
