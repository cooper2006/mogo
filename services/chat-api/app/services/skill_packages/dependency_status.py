"""Read dependency preparation state through the authenticated manager API."""

from __future__ import annotations

import os

import httpx
from app.core.http_limits import read_bounded_json_async
from app.core.sandbox_env import sandbox_env


async def dependency_status(digest: str) -> str:
    url = sandbox_env("SANDBOX_MANAGER_URL", "").strip().rstrip("/")
    if not url:
        return "disabled"
    token = sandbox_env("SANDBOX_MANAGER_TOKEN", "")
    if len(token) < 32:
        return "unavailable"
    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            async with client.stream(
                "GET",
                f"{url}/v1/skill-environments/{digest}",
                headers={"Authorization": f"Bearer {token}"},
            ) as response:
                response.raise_for_status()
                return str((await read_bounded_json_async(response)).get("status") or "unavailable")
    except (httpx.HTTPError, ValueError):
        return "unavailable"
