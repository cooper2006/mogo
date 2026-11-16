"""060 G3 (B1, 2026-11-16 design review): recovery projection parity.

The live path (``turn_runner``) classifies every assistant reply through
``classified_turn_events`` before projecting, so a text-only message that the
turn continues past is stored as ``commentary``, not ``final_answer``. The
recovery path (``ingest_once``) must derive the SAME kind — otherwise a resumed
turn re-labels mid-turn chatter as the final answer (``_assistant_text``
collects only ``final_answer`` items).

These tests compare the recovery path's projected ``assistant_kind`` values
against the live classifier fed the identical event sequence.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from app.dsh_runtime.contracts import KernelEventEnvelope, KernelEventSource
from app.dsh_runtime.turn_reply_buffer import classified_turn_events
from app.dsh_runtime.turn_recovery import TurnTerminalRecovery

_BINDING = {
    "binding_id": "b1",
    "kernel_session_id": "s1",
    "event_cursor": 0,
    "tenant_id": "t1",
    "user_id": "u1",
    "conversation_id": "c1",
    "profile_version": "p1",
}


def _envelope(*, event_id: str, cursor: int, type_: str, payload: dict) -> KernelEventEnvelope:
    return KernelEventEnvelope(
        event_id=event_id,
        runtime_id="r1",
        session_id="s1",
        profile_version="p1",
        cursor=cursor,
        type=type_,
        occurred_at=datetime(2026, 11, 16, 12, 0, tzinfo=timezone.utc),
        payload=payload,
        source=KernelEventSource(kernel_version="0.1.0", native_event_type=None),
    )


def _events() -> list[KernelEventEnvelope]:
    # A text-only reply followed by a tool call: the live classifier must
    # label the reply "commentary" because the turn continues.
    return [
        _envelope(
            event_id="e1",
            cursor=1,
            type_="agent.message.completed",
            payload={"message": {"content": [{"type": "text", "text": "let me check"}]}},
        ),
        _envelope(
            event_id="e2",
            cursor=2,
            type_="tool.call.started",
            payload={"callId": "call-1", "name": "web.search"},
        ),
    ]


def _live_expectation(events: list[KernelEventEnvelope]) -> list[str | None]:
    async def _source():
        for event in events:
            yield event

    async def _run():
        return [kind async for _event, kind in classified_turn_events(_source(), 0)]

    return asyncio.run(_run())


def _recovery_projected_kinds(events: list[KernelEventEnvelope]) -> list[object]:
    seen: list[object] = []

    class _FakeEvents:
        def project(self, event, **kwargs):
            seen.append(kwargs.get("assistant_kind", "<missing>"))
            return {"type": "noop", "item_kind": None}

        async def persist_batch(self, writes, **kwargs):
            return None

    recovery = TurnTerminalRecovery.__new__(TurnTerminalRecovery)
    recovery._gateway = SimpleNamespace(events_once=lambda *_a, **_k: _async(events))
    recovery._profiles = SimpleNamespace(get=lambda *_a, **_k: _async(None))
    recovery._bindings = SimpleNamespace(advance_cursor=lambda *_a, **_k: _async(None))
    recovery._authoritative_deliveries = None
    recovery._events = _FakeEvents()
    # Bypass terminal finalization; this test covers projection only.
    recovery.finalize_persisted_terminal = lambda **_kw: _async(True)

    async def _run():
        await recovery.ingest_once(binding=_BINDING, message_id="m1")

    asyncio.run(_run())
    return seen


def _async(value):
    async def _inner(*_a, **_k):
        return value

    return _inner()


def test_recovery_projection_assistant_kind_matches_live_classifier(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.dsh_runtime.turn_recovery.tool_presentations", lambda _profile: {}
    )
    events = _events()
    live = _live_expectation(events)
    assert live[:1] == ["commentary"], "live classifier must label the reply commentary"

    recovered = _recovery_projected_kinds(events)
    assert recovered == live, (
        "recovery path must project with the same assistant_kind the live path uses"
    )
