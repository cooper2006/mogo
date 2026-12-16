"""Constant-time comparisons that tolerate non-ASCII request values."""

from __future__ import annotations

import hmac
from typing import Any


def constant_time_equals(candidate: Any, expected: Any) -> bool:
    if not candidate or not expected:
        return False
    try:
        left = candidate if isinstance(candidate, bytes) else str(candidate).encode("utf-8", "surrogatepass")
        right = expected if isinstance(expected, bytes) else str(expected).encode("utf-8", "surrogatepass")
    except (TypeError, ValueError, UnicodeEncodeError):
        return False
    return hmac.compare_digest(left, right)
