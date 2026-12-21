"""Regression: an LLM call's token usage must actually reach the dispatcher.

The production symptom was silent: chats ran and the model gateway logged
successful streams, but ``token_usage_logs`` stayed empty so the Admin
Dashboard ``metrics`` section was all zeros. Root cause: ``submit()`` is a
coroutine, while ``InstrumentedLLMClient._submit_record`` called it without
``await`` from a ``finally`` block, producing
``RuntimeWarning: coroutine 'TokenUsageDispatcher.submit' was never awaited``.
"""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest

from app.llm.instrumented_client import InstrumentedLLMClient
from app.llm.types import LLMResponse, Message, Role
from app.token_usage.models import TokenUsageRecord


def _response() -> LLMResponse:
    return LLMResponse(
        message=Message(role=Role.ASSISTANT, content="ok"),
        usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    )


class _Inner:
    async def ainvoke(self, messages, **kwargs) -> LLMResponse:
        return _response()

    async def astream(self, messages, **kwargs):
        yield _response()

    def consume_invocation_record(self):
        return None


@pytest.mark.asyncio
async def test_ainvoke_awaits_usage_submission() -> None:
    submitted: list[TokenUsageRecord] = []

    async def fake_submit(record: TokenUsageRecord) -> bool:
        submitted.append(record)
        return True

    client = InstrumentedLLMClient(
        _Inner(), model_name="m", model_id="m1",
        output_spec={"tenant_id": "t1", "user_id": "u1", "session_id": "s1"},
    )
    with patch(
        "app.infrastructure.runtime_services.token_usage_dispatcher.submit",
        new=fake_submit,
    ):
        await client.ainvoke([])

    assert len(submitted) == 1, "submit coroutine was created but never awaited"
    assert submitted[0].tenant_id == "t1"
    assert submitted[0].total_tokens == 15


@pytest.mark.asyncio
async def test_astream_awaits_usage_submission() -> None:
    submitted: list[TokenUsageRecord] = []

    async def fake_submit(record: TokenUsageRecord) -> bool:
        submitted.append(record)
        return True

    client = InstrumentedLLMClient(
        _Inner(), model_name="m", model_id="m1",
        output_spec={"tenant_id": "t1", "user_id": "u1"},
    )
    with patch(
        "app.infrastructure.runtime_services.token_usage_dispatcher.submit",
        new=fake_submit,
    ):
        async for _ in client.astream([]):
            pass

    assert len(submitted) == 1, "stream usage was never submitted"


@pytest.mark.asyncio
async def test_stream_cancellation_marks_record_cancelled() -> None:
    """取消是 BaseException：不得被记为 completed。"""
    submitted: list[TokenUsageRecord] = []

    async def fake_submit(record: TokenUsageRecord) -> bool:
        submitted.append(record)
        return True

    class _CancelledInner(_Inner):
        async def astream(self, messages, **kwargs):
            if False:
                yield _response()
            raise asyncio.CancelledError()

    client = InstrumentedLLMClient(
        _CancelledInner(), model_name="m", model_id="m1",
        output_spec={"tenant_id": "t1", "user_id": "u1"},
    )
    with patch(
        "app.infrastructure.runtime_services.token_usage_dispatcher.submit",
        new=fake_submit,
    ):
        with pytest.raises(asyncio.CancelledError):
            async for _ in client.astream([]):
                pass

    assert len(submitted) == 1
    assert submitted[0].status == "cancelled"


@pytest.mark.asyncio
async def test_explicit_llm_request_id_is_reused_and_not_forwarded() -> None:
    """显式 llm_request_id 复用为记录主键，且不下发给 provider。"""
    submitted: list[TokenUsageRecord] = []
    seen_kwargs: list[dict] = []

    async def fake_submit(record: TokenUsageRecord) -> bool:
        submitted.append(record)
        return True

    class _KwInner(_Inner):
        async def astream(self, messages, **kwargs):
            seen_kwargs.append(dict(kwargs))
            yield _response()

    client = InstrumentedLLMClient(
        _KwInner(), model_name="m", model_id="m1",
        output_spec={"tenant_id": "t1", "user_id": "u1"},
    )
    with patch(
        "app.infrastructure.runtime_services.token_usage_dispatcher.submit",
        new=fake_submit,
    ):
        async for _ in client.astream([], llm_request_id="stable-abc"):
            pass

    assert len(submitted) == 1
    assert submitted[0].request_id == "llm_stable-abc"
    assert "llm_request_id" not in seen_kwargs[0]
