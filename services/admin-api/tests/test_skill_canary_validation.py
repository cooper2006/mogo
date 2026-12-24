"""Validation tests for canary rollout numeric payload fields."""

from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException

from app.api.routes import skill_canary


@pytest.mark.parametrize(
    "raw",
    [
        "abc",
        [{"ratio": "abc"}],
        [{"ratio": "0.5", "min_samples": "abc"}],
    ],
)
def test_parse_ladder_rejects_invalid_numbers(raw) -> None:
    with pytest.raises(HTTPException) as exc:
        skill_canary._parse_ladder(raw, 1.0)
    assert exc.value.status_code == 400


@pytest.mark.parametrize(
    "payload",
    [
        {"skill_id": "s", "version": "abc"},
        {"skill_id": "s", "version": 1, "stable_version": "abc"},
        {"skill_id": "s", "version": 1, "current_step": "abc"},
    ],
)
def test_create_rollout_rejects_invalid_numbers(payload) -> None:
    with pytest.raises(HTTPException) as exc:
        asyncio.run(skill_canary.create_rollout(payload, actor={}))
    assert exc.value.status_code == 400


def test_record_rollout_calls_rejects_invalid_numbers(monkeypatch) -> None:
    async def _noop(*args, **kwargs):
        return None

    monkeypatch.setattr(skill_canary, "get_db", lambda: {})
    monkeypatch.setattr(skill_canary, "_require_skill_access", _noop)
    for payload in ({"calls": "abc"}, {"errors": "abc"}):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(skill_canary.record_rollout_calls("s", payload, actor={}))
        assert exc.value.status_code == 400
