"""Round 18: bounded in-memory limiter, non-ASCII comparisons and malformed TOTP."""

from __future__ import annotations

import json

import pytest
from fastapi import HTTPException

from app.api.routes import auth as auth_routes
from app.api.routes.auth import _verify_sso_token
from app.core.rate_limiter import RateLimiter
from app.core.totp import compute_totp, generate_secret, verify_totp
from app.security.service_token import _b64encode, _sign, _signature_matches


def test_rate_limiter_fallback_bounds_attempts_and_keys() -> None:
    limiter = RateLimiter(window_seconds=300, max_attempts=2, max_keys=3)
    for _ in range(5):
        limiter.record_failure("same-key")
    assert len(limiter._fallback["same-key"]) == 2
    assert limiter.check("same-key") is False

    for index in range(10):
        limiter.record_failure(f"other-{index}")
    assert len(limiter._fallback) <= 3

    limiter2 = RateLimiter(window_seconds=300, max_attempts=2, max_keys=3)
    assert limiter2.check("absent") is True
    assert limiter2._fallback == {}


def test_verify_totp_rejects_malformed_input_without_raising() -> None:
    assert verify_totp("not-valid-base32-密钥", "123456") is False
    assert verify_totp(generate_secret(), "１２３４５６") is False
    assert verify_totp(generate_secret(), "你好你好你好") is False
    secret = generate_secret()
    assert verify_totp(secret, compute_totp(secret)) is True


def test_service_token_signature_comparison_rejects_non_ascii_expected() -> None:
    assert _signature_matches("secret", "unsigned", "签名") is False
    assert _signature_matches("secret", "unsigned", _sign("secret", "unsigned")) is True


def test_sso_signature_verification_rejects_non_ascii_signature(monkeypatch) -> None:
    monkeypatch.setattr(auth_routes.settings, "jwt_secret", "s" * 48)
    payload = {
        "sub": {"username": "alice", "tenant_id": "tenant-1", "session_id": "sess-1"},
        "exp": 4_000_000_000,
        "typ": "admin_sso",
    }
    encoded_payload = _b64encode(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    with pytest.raises(HTTPException) as exc:
        _verify_sso_token(f"{encoded_payload}.签名")
    assert exc.value.status_code == 401
