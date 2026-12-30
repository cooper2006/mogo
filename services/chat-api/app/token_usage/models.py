from __future__ import annotations
from app.core.tenant import DEFAULT_TENANT_ID

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class TokenUsageRecord(BaseModel):
    request_id: str
    call_tools: list[str] = Field(default_factory=list)
    call_kind: str = ""
    call_caption: str = ""
    user_request_id: str = ""
    tenant_id: str = DEFAULT_TENANT_ID
    user_id: str = ""
    session_id: str = ""
    trace_id: str = ""
    stage: str = ""
    intent: str = ""
    node_id: str = ""
    # 035 US1 (T015): cost-attribution dimensions, backfilled by the runtime so
    # dashboard cost attribution can bucket by agent / space without guessing.
    # Empty string means "no source in this call" — never fabricate a value.
    agent_id: str = ""
    skill_id: str = ""
    project_id: str = ""  # 046 FR-005: workspace_id 改名 project_id
    status: str = "completed"
    model_name: str = ""
    model_id: str = ""
    prompt: str = ""
    request_title_zh: str = ""
    request_title_en: str = ""
    request_payload: Dict[str, Any] = Field(default_factory=dict)
    response_payload: Dict[str, Any] = Field(default_factory=dict)
    start_time: int = 0
    end_time: int = 0
    total_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    push_status: str = "pending"
    push_error: str = ""
    # 007 US4 (T018/T019): estimated cost of the call (USD, token count x 008 MODEL_PRICES unit price).
    cost_estimate_usd: float = 0.0
    # 007 FR-7: resilience events (failover_from / failover_to / degradation_step)
    # carried on the same record; None means no resilience event occurred.
    resilience_events: Optional[Dict[str, Any]] = None
    # 040 (R-10): model tier actually served and the tier the caller declared.
    # Kept as top-level fields on purpose — ``resilience_events`` is reserved for
    # the 007 failover trio only. Empty string means "not tiered" / "no declaration".
    tier: str = ""
    tier_declared: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))


class TokenUsagePushResult(BaseModel):
    enabled: bool = False
    pushed: bool = False
    error: str = ""
