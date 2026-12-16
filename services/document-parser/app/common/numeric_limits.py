"""Bounded integer parsing for untrusted service configuration."""

from __future__ import annotations

from typing import Any


def bounded_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    """Parse value as int, clamping it into [minimum, maximum]."""
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return default
    return max(minimum, min(parsed, maximum))
