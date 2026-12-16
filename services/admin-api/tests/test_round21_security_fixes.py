"""Round 21 audit regression tests: rate limiter key bounds and vendored copies."""
from __future__ import annotations

import hashlib
from pathlib import Path

from app.common.dependency_guard import RateLimiter


def test_rate_limiter_evicts_oldest_idle_key():
    limiter = RateLimiter(max_keys=3)
    for index in range(3):
        limiter._refill(f"tenant-{index}")
    limiter._refill("tenant-3")
    assert len(limiter._tokens) == 3
    assert "tenant-0" not in limiter._tokens
    assert "tenant-3" in limiter._tokens


def test_rate_limiter_zero_max_keys_is_clamped():
    limiter = RateLimiter(max_keys=0)
    limiter._refill("tenant-0")
    limiter._refill("tenant-1")
    assert len(limiter._tokens) == 1


def test_vendored_dependency_guard_copies_stay_in_sync():
    services = Path(__file__).resolve().parents[2]
    paths = [
        services / "common/dependency_guard.py",
        services / "document-parser/app/common/dependency_guard.py",
        services / "chat-api/app/common/dependency_guard.py",
        services / "admin-api/app/common/dependency_guard.py",
    ]
    digests = {hashlib.md5(path.read_bytes()).hexdigest() for path in paths}
    assert len(digests) == 1, f"dependency_guard copies diverged: {digests}"
