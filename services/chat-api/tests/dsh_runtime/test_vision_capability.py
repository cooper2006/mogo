from __future__ import annotations

import asyncio

import pytest

from app.enterprise_capabilities.runtime import adapters
from app.enterprise_capabilities.availability import checks
from app.enterprise_capabilities.runtime.contracts import CapabilityExecutionContext
from app.llm.configured_models import get_configured_model_context


def _context() -> CapabilityExecutionContext:
    return CapabilityExecutionContext(
        tenant_id="tenant-vision",
        user_id="user-vision",
        conversation_id="conversation-vision",
        kernel_session_id="kernel-vision",
        profile_version="profile-vision",
        action_id="action-vision",
    )




def test_image_extract_facts_reports_missing_vision_model(monkeypatch: pytest.MonkeyPatch) -> None:
    async def resolve_model(tenant_id: str, user_id: str):
        return None

    monkeypatch.setattr(checks, "vision_model", resolve_model)

    result = asyncio.run(adapters.image_extract_facts({"images": []}, _context()))

    assert result == {
        "success": False,
        "ok": False,
        "error": "vision_model_unavailable",
        "message": "No active Vision model is configured for this organization.",
    }
