"""Resolve server Runtime placement from the sandbox control plane.

Deferred plugin placement is opt-in and must fail closed: any control-plane
error, timeout, missing configuration or unknown mode value leaves the session
on the legacy full-eager path.  A successful observation is cached monotonically
per control-plane base URL so a turn never blocks on the control plane, and a
failed refresh never revokes a previously confirmed opt-in.
"""

from __future__ import annotations

from time import monotonic

import httpx

from app.core.sandbox_env import sandbox_env

# (observed_at, on_demand) keyed by control-plane base URL.
_confirmed: dict[str, tuple[float, bool]] = {}

_TIMEOUT_SECONDS = 2
_ON_DEMAND_MODES = frozenset({"on_demand"})


async def uses_on_demand_runtime() -> bool:
    base = sandbox_env("SANDBOX_MANAGER_URL", "").strip().rstrip("/")
    token = sandbox_env("SANDBOX_MANAGER_TOKEN", "")
    if not base or not token:
        return False
    started = monotonic()
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS, trust_env=False) as client:
            response = await client.get(
                f"{base}/v1/settings",
                headers={"Authorization": f"Bearer {token}"},
            )
            response.raise_for_status()
            mode = response.json().get("runtime_mode")
            # 'forced' is reserved but behaves as off on MOGO (spec Q1). Only a
            # successful on_demand observation advances the monotonic cache.
            if mode in _ON_DEMAND_MODES and started >= _confirmed.get(base, (0, False))[0]:
                _confirmed[base] = (started, True)
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        pass
    return _confirmed.get(base, (0, False))[1]
