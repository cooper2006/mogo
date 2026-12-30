from __future__ import annotations

import asyncio
import logging

import httpx

from app.dsh_runtime.model_gateway.service import ModelGatewayRequest, ModelGatewayService
from app.dsh_runtime.model_gateway.token import ModelGatewayClaims
from app.llm.types import LLMResponse, Message, Role


class SequenceClient:
    def __init__(self, attempts: list[list[LLMResponse]]) -> None:
        self.attempts = attempts
        self.calls = 0

    async def astream(self, _messages, **_kwargs):
        response = self.attempts[self.calls]
        self.calls += 1
        for chunk in response:
            yield chunk


def _chunk(text: str = "", tool_calls=None) -> LLMResponse:
    return LLMResponse(message=Message(role=Role.ASSISTANT, content=text, tool_calls=tool_calls))


async def _events(client: SequenceClient) -> list[dict]:
    async def factory(*_args):
        return client

    request = ModelGatewayRequest(
        profileVersion="profile-a", modelInstanceId="model-a",
        provider="askai-model-gateway", model="test-model",
        messages=[{"role": "user", "content": "test"}],
    )
    claims = ModelGatewayClaims(
        tenant_id="tenant-a", user_id="user-a", profile_version="profile-a", model_instance_id="model-a",
        issued_at=1, expires_at=2,
    )
    stream = await ModelGatewayService(factory).stream(request, claims)
    return [event async for event in stream]


def test_empty_attempt_retries_then_delivers_text():
    client = SequenceClient([[], [_chunk("answer")]])
    events = asyncio.run(_events(client))
    assert client.calls == 2
    assert [event["type"] for event in events] == ["text-delta", "finish"]
    assert events[0]["text"] == "answer"


def test_repeated_empty_attempt_is_an_error_not_a_success():
    client = SequenceClient([[], []])
    events = asyncio.run(_events(client))
    assert client.calls == 2
    assert [event["type"] for event in events] == ["error"]
    assert events[0]["error"]["code"] == "empty_model_response"
    assert events[0]["error"]["retryable"] is True


def test_existing_text_or_tool_call_is_not_retried(caplog):
    caplog.set_level(logging.INFO, logger="app.dsh_runtime.model_gateway.tool_diagnostics")
    text_client = SequenceClient([[_chunk("answer")]])
    assert [event["type"] for event in asyncio.run(_events(text_client))] == ["text-delta", "finish"]
    assert text_client.calls == 1
    assert "incoming_count=0 incoming_names=[] visible_count=0" in caplog.text
    assert "raw_call_fragment_count=0 valid_call_count=0" in caplog.text

    tool_client = SequenceClient([[_chunk(tool_calls=[{
        "index": 0, "id": "call-1", "name": "lookup", "arguments": "{}",
    }])]])
    assert [event["type"] for event in asyncio.run(_events(tool_client))] == ["tool-call", "finish"]
    assert tool_client.calls == 1
    assert "model_gateway_tool_result" in caplog.text
    assert "valid_call_count=1" in caplog.text
    assert "call_names=['lookup']" in caplog.text


def test_missing_tool_call_id_is_visible_in_diagnostics(caplog):
    caplog.set_level(logging.INFO, logger="app.dsh_runtime.model_gateway.tool_diagnostics")
    client = SequenceClient([[_chunk(tool_calls=[{
        "index": 0, "id": "", "name": "lookup", "arguments": "{}",
    }])]])
    events = asyncio.run(_events(client))
    assert [event["type"] for event in events] == ["error"]
    assert "incomplete_call_count=1" in caplog.text
    assert "incomplete_names=['lookup']" in caplog.text
    assert "missing_id_count=1" in caplog.text


def test_provider_error_after_text_does_not_retry():
    class InterruptedClient(SequenceClient):
        async def astream(self, _messages, **_kwargs):
            self.calls += 1
            yield _chunk("partial")
            raise RuntimeError("provider stream interrupted")

    client = InterruptedClient([])
    events = asyncio.run(_events(client))
    assert client.calls == 1
    assert [event["type"] for event in events] == ["text-delta", "error"]


def test_empty_retry_reuses_single_llm_request_id(monkeypatch) -> None:
    """Retry of an empty stream must bill under one llm_request_id, not two."""
    from unittest.mock import patch

    from app.infrastructure import runtime_services
    from app.llm.instrumented_client import InstrumentedLLMClient

    submitted: list = []

    async def fake_submit(record):
        submitted.append(record)
        return True

    monkeypatch.setattr(runtime_services.token_usage_dispatcher, "submit", fake_submit)

    inner = SequenceClient([[], [_chunk("answer")]])
    inner.consume_invocation_record = lambda: None  # type: ignore[attr-defined]

    async def create_client(_model_instance_id, **kwargs):
        return InstrumentedLLMClient(
            inner,
            model_name="test-model",
            model_id="model-a",
            output_spec=kwargs.get("output_spec", {}),
        )

    request = ModelGatewayRequest(
        profileVersion="profile-a", modelInstanceId="model-a",
        provider="askai-model-gateway", model="test-model",
        messages=[{"role": "user", "content": "test"}],
    )
    claims = ModelGatewayClaims(
        tenant_id="tenant-a", user_id="user-a", profile_version="profile-a",
        model_instance_id="model-a", issued_at=1, expires_at=2,
    )
    with patch(
        "app.dsh_runtime.model_gateway.service.get_llm_client_by_model_id",
        side_effect=create_client,
    ):
        async def run():
            stream = await ModelGatewayService().stream(request, claims)
            return [event async for event in stream]

        events = asyncio.run(run())

    assert events[0]["text"] == "answer"
    assert inner.calls == 2
    assert len(submitted) == 2
    assert submitted[0].request_id == submitted[1].request_id
def test_transient_failure_delegates_only_unpublished_attempts_to_host():
    for failure, code in (
        (httpx.RemoteProtocolError("incomplete chunked read"), "model_transport"),
        (httpx.ReadError("reset"), "model_transport"),
        (httpx.ReadTimeout(""), "model_timeout"),
    ):
        for partial in (_chunk(), _chunk("partial"), _chunk(tool_calls=[{"index": 0, "arguments_delta": "{"}])):
            class Interrupted(SequenceClient):
                async def astream(self, messages, **kwargs):
                    self.calls += 1
                    yield partial
                    raise failure

            client = Interrupted([])
            events = asyncio.run(_events(client))
            assert client.calls == 1
            assert events[-1]["error"]["code"] == code
            assert events[-1]["error"]["retryable"] == (not partial.content and not partial.tool_calls)
            assert not any(event["type"] == "tool-call" for event in events)
