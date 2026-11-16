import asyncio

import pytest

from app.enterprise_capabilities.browser.engine.human_recording_handoff import begin_recorded_human_handoff


def test_recording_failure_does_not_block_human_ownership() -> None:
    calls = []

    class Bridge:
        async def send_command(self, command, **kwargs):
            calls.append((command, kwargs))
            if command == "recording_start":
                raise RuntimeError("recorder unavailable")

    active_id = asyncio.run(begin_recorded_human_handoff(
        Bridge(), recording_id="assist-1", run_id="run-1",
        node_id="browser", category="browser",
    ))

    assert active_id == ""
    assert [command for command, _ in calls] == ["recording_start", "set_owner"]


def test_ownership_transfer_failure_propagates_for_fail_closed_resume() -> None:
    """A7 (2026-11-16 design review): a failed ``set_owner`` must raise.

    The resume path aborts (fail-closed) when the handoff call raises, so the
    first human click can never land in the ownership race window. If this
    helper swallowed ownership-transfer errors, the abort would never fire.
    """

    class Bridge:
        async def send_command(self, command, **kwargs):
            if command == "set_owner":
                raise RuntimeError("ownership transfer refused")

    with pytest.raises(RuntimeError, match="ownership transfer refused"):
        asyncio.run(begin_recorded_human_handoff(
            Bridge(), recording_id="assist-1", run_id="run-1",
            node_id="browser", category="browser",
        ))

