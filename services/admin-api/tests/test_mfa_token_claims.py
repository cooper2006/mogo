"""MFA challenge tokens must not be usable as full admin access tokens."""

import pytest

from app.core.security import (
    create_access_token,
    decode_access_token,
    decode_mfa_pending_token,
)
from app.core.token_claims import (
    MFA_PENDING_TOKEN_AUDIENCE,
    MFA_PENDING_TOKEN_ISSUER,
    MFA_PENDING_TOKEN_TYPE,
)


def _mfa_token() -> str:
    token, _, _ = create_access_token(
        {"username": "admin", "tenant_id": "default", "mfa_pending": True},
        expires_in_seconds=300,
        token_type=MFA_PENDING_TOKEN_TYPE,
        issuer=MFA_PENDING_TOKEN_ISSUER,
        audience=MFA_PENDING_TOKEN_AUDIENCE,
    )
    return token


def test_mfa_token_is_rejected_as_access_token() -> None:
    with pytest.raises(ValueError, match="Invalid token type"):
        decode_access_token(_mfa_token())


def test_mfa_token_is_accepted_by_mfa_decoder() -> None:
    payload = decode_mfa_pending_token(_mfa_token())
    assert payload["sub"]["username"] == "admin"
    assert payload["sub"]["mfa_pending"] is True


def test_access_token_is_rejected_by_mfa_decoder() -> None:
    token, _, _ = create_access_token({"username": "admin", "tenant_id": "default"})
    with pytest.raises(ValueError, match="Invalid token type"):
        decode_mfa_pending_token(token)
