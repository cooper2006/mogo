"""Webhook security (013 FR-13 / clarify OQ-4).

Inbound webhooks are authenticated with an **HMAC-SHA256** signature and protected
against replay by a **nonce cache** with a 5-minute window. Credentials are never
committed — they are injected via the environment / secret store (FR-8).
"""

from __future__ import annotations

from app.core.secure_compare import constant_time_equals

import hashlib
import hmac
import time
from dataclasses import dataclass, field

REPLAY_WINDOW_SECONDS = 300  # 5 minutes

# Hard cap on distinct nonces retained within the replay window. Without a
# bound, a flood of signed requests with unique nonces grows _seen forever.
MAX_NONCE_ENTRIES = 10000

# Key prefix for the shared (Redis) nonce store used by SharedNonceCache.
REDIS_NONCE_KEY_PREFIX = "mogo:im:webhook:nonce:"


class WebhookSignatureError(PermissionError):
    """Raised when a webhook signature is missing, malformed, or invalid."""


def sign_payload(*, secret: str, body: bytes, nonce: str, timestamp: int) -> str:
    """Compute the HMAC-SHA256 signature over ``nonce.timestamp.body``."""
    if not secret:
        raise WebhookSignatureError("webhook secret is not configured")
    message = f"{nonce}.{int(timestamp)}.".encode("utf-8") + body
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_signature(
    *,
    secret: str,
    body: bytes,
    nonce: str,
    timestamp: int,
    signature: str,
    now: int | None = None,
    window_seconds: int = REPLAY_WINDOW_SECONDS,
) -> None:
    """Verify a webhook signature, raising ``WebhookSignatureError`` on failure.

    Rejects:
    * a missing/empty signature;
    * a timestamp outside the replay window;
    * a signature that does not match (constant-time compare).
    """
    if not signature:
        raise WebhookSignatureError("missing signature")
    current = int(now if now is not None else time.time())
    if abs(current - int(timestamp)) > int(window_seconds):
        raise WebhookSignatureError("timestamp outside the replay window")
    expected = sign_payload(secret=secret, body=body, nonce=nonce, timestamp=timestamp)
    if not constant_time_equals(expected, signature):
        raise WebhookSignatureError("signature mismatch")


@dataclass
class NonceCache:
    """Short-lived nonce cache used to reject replayed webhooks (5-minute window)."""

    window_seconds: int = REPLAY_WINDOW_SECONDS
    _seen: dict[str, int] = field(default_factory=dict)

    def _evict(self, now: int) -> None:
        expired = [nonce for nonce, at in self._seen.items() if now - at > self.window_seconds]
        for nonce in expired:
            self._seen.pop(nonce, None)

    def check_and_store(self, nonce: str, *, now: int | None = None) -> bool:
        """Record ``nonce``; returns False when it is a replay.

        A repeated nonce within the window is a replay and must be rejected.
        """
        if not nonce:
            raise WebhookSignatureError("missing nonce")
        current = int(now if now is not None else time.time())
        self._evict(current)
        if nonce in self._seen:
            return False
        if len(self._seen) >= MAX_NONCE_ENTRIES:
            oldest = min(self._seen, key=self._seen.get)
            self._seen.pop(oldest, None)
        self._seen[nonce] = current
        return True

    def __len__(self) -> int:
        return len(self._seen)


@dataclass
class SharedNonceCache:
    """Replay-protection nonce store shared across chat-api replicas.

    Uses a Redis SET key value NX EX window so a webhook replayed against a
    different worker is still rejected. Falls back to the in-process
    NonceCache when Redis is not configured or unreachable (single-instance
    semantics, same degradation contract as ProjectIdResolver).

    Keys are derived from the nonce only and carry a TTL equal to the replay
    window, so the Redis keyspace stays bounded by the window and never grows
    without bound.
    """

    window_seconds: int = REPLAY_WINDOW_SECONDS
    redis_url: str = ""
    key_prefix: str = REDIS_NONCE_KEY_PREFIX
    _memory: "NonceCache | None" = field(default=None, repr=False)
    _redis: "object | None" = field(default=None, repr=False)

    @property
    def backend(self) -> str:
        return "redis" if self._redis is not None else "memory"

    def _connect(self) -> None:
        if self._redis is not None or not self.redis_url:
            return
        try:
            import redis as _redis_mod

            client = _redis_mod.Redis.from_url(
                self.redis_url,
                socket_timeout=2,
                socket_connect_timeout=2,
                health_check_interval=30,
            )
            client.ping()
            self._redis = client
        except Exception:
            self._redis = None

    def _memory_cache(self) -> "NonceCache":
        if self._memory is None:
            self._memory = NonceCache(window_seconds=self.window_seconds)
        return self._memory

    def check_and_store(self, nonce: str, *, now: int | None = None) -> bool:
        """Record nonce; returns False when it is a replay.

        Mirrors NonceCache semantics; raises WebhookSignatureError on an
        empty nonce so the caller can answer 401 consistently.
        """
        if not nonce:
            raise WebhookSignatureError("missing nonce")
        self._connect()
        if self._redis is not None:
            try:
                key = f"{self.key_prefix}{nonce}"
                # SET NX EX is atomic: only the first replica to see the nonce
                # wins, every later arrival sees False.
                return bool(
                    self._redis.set(
                        key,
                        int(now if now is not None else time.time()),
                        nx=True,
                        ex=max(1, int(self.window_seconds)),
                    )
                )
            except Exception:
                # Redis went away mid-request: degrade to the in-process cache
                # rather than turning replay protection into an outage.
                self._redis = None
        return self._memory_cache().check_and_store(nonce, now=now)
