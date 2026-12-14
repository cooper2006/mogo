"""Tests for the A2A gateway core (feature 012): AgentCard / JSON-RPC / lifecycle."""

from __future__ import annotations

import pytest

from app.a2a.agent_card import (
    A2A_PROTOCOL_VERSION,
    AgentCard,
    AgentCardError,
    AgentSkill,
    build_agent_card,
    parse_agent_card,
)
from app.a2a.protocol import (
    ERROR_CODES,
    ERROR_INVALID_PARAMS,
    ERROR_INVALID_REQUEST,
    ERROR_METHOD_NOT_FOUND,
    ERROR_MOGO_DENIED,
    METHOD_MESSAGE_SEND,
    METHOD_TASKS_GET,
    METHOD_TASKS_RESULT,
    SUPPORTED_METHODS,
    JsonRpcError,
    JsonRpcRequest,
    JsonRpcResponse,
    TaskLifecycle,
    TaskState,
    rpc_error_from_denial,
)


# --- AgentCard ---------------------------------------------------------------

def test_agent_card_requires_id_and_name() -> None:
    with pytest.raises(AgentCardError):
        AgentCard(agent_id="", name="x")
    with pytest.raises(AgentCardError):
        AgentCard(agent_id="a", name="")


def test_agent_card_rejects_unknown_auth_method() -> None:
    with pytest.raises(AgentCardError):
        AgentCard(agent_id="a", name="n", auth_method="magic")


def test_agent_card_url_uses_standard_path() -> None:
    card = AgentCard(agent_id="agent-1", name="Sales Agent", tenant_id="t1")
    assert card.url() == "/a2a/t1/agent-1"


def test_agent_card_as_dict_has_required_fields() -> None:
    card = AgentCard(
        agent_id="a",
        name="Agent",
        description="d",
        skills=[AgentSkill(id="s1", name="Query")],
    )
    payload = card.as_dict()
    assert payload["name"] == "Agent"
    assert payload["version"] == A2A_PROTOCOL_VERSION
    assert payload["authentication"]["schemes"] == ["api_key"]
    assert payload["skills"][0]["id"] == "s1"
    assert "inputModes" in payload["skills"][0]


def test_agent_skill_requires_id() -> None:
    with pytest.raises(AgentCardError):
        AgentSkill(id="")


def test_build_agent_card_returns_none_when_not_exposed() -> None:
    assert build_agent_card(agent_id="a", name="A") is None  # a2a_exposed defaults False


def test_build_agent_card_when_exposed() -> None:
    card = build_agent_card(
        agent_id="a",
        name="A",
        a2a_exposed=True,
        capabilities=[{"id": "crm.query", "name": "CRM Query"}],
    )
    assert card is not None
    assert [skill.id for skill in card.skills] == ["crm.query"]


def test_build_agent_card_skips_capabilities_without_id() -> None:
    card = build_agent_card(agent_id="a", name="A", a2a_exposed=True, capabilities=[{"name": "no-id"}])
    assert card is not None and card.skills == []


def test_parse_agent_card_dify_fields() -> None:
    card = parse_agent_card(
        {
            "name": "Remote",
            "description": "d",
            "url": "https://example/a2a",
            "protocolVersion": "1.0",
            "authentication": {"schemes": ["oauth2"]},
            "skills": [{"id": "s1", "name": "S1"}],
        }
    )
    assert card.name == "Remote"
    assert card.endpoint == "https://example/a2a"
    assert card.auth_method == "oauth2"
    assert card.skills[0].id == "s1"


def test_parse_agent_card_tolerates_unknown_auth_scheme() -> None:
    card = parse_agent_card({"name": "R", "authentication": {"schemes": ["mutual_tls"]}})
    assert card.auth_method == "api_key"


def test_parse_agent_card_requires_name() -> None:
    with pytest.raises(AgentCardError):
        parse_agent_card({"description": "no name"})


# --- JSON-RPC request validation ---------------------------------------------

def test_supported_methods_are_the_a2a_three() -> None:
    assert SUPPORTED_METHODS == (METHOD_MESSAGE_SEND, METHOD_TASKS_GET, METHOD_TASKS_RESULT)


def test_request_rejects_bad_jsonrpc_version() -> None:
    error = JsonRpcRequest(method=METHOD_MESSAGE_SEND, jsonrpc="1.0").validate()
    assert error is not None and error.code == ERROR_INVALID_REQUEST


def test_request_rejects_unknown_method() -> None:
    error = JsonRpcRequest(method="tasks/delete").validate()
    assert error is not None and error.code == ERROR_METHOD_NOT_FOUND


def test_request_accepts_valid_method() -> None:
    assert JsonRpcRequest(method=METHOD_MESSAGE_SEND, params={"x": 1}).validate() is None


def test_response_shape_with_result() -> None:
    payload = JsonRpcResponse(id=1, result={"ok": True}).as_dict()
    assert payload["result"] == {"ok": True}
    assert "error" not in payload


def test_response_shape_with_error() -> None:
    payload = JsonRpcResponse(id=1, error=JsonRpcError(ERROR_INVALID_PARAMS, "bad")).as_dict()
    assert payload["error"]["code"] == ERROR_INVALID_PARAMS


def test_rpc_error_from_denial_maps_to_mogo_code() -> None:
    error = rpc_error_from_denial(layer="rbac", reason="no code", status_code=403)
    assert error.code == ERROR_MOGO_DENIED
    assert error.data["layer"] == "rbac"
    assert error.data["statusCode"] == 403


def test_error_codes_include_mogo_denied() -> None:
    assert ERROR_CODES["mogo_denied"] == ERROR_MOGO_DENIED


# --- task lifecycle / idempotency --------------------------------------------

def test_submit_creates_task() -> None:
    lifecycle = TaskLifecycle()
    task, created = lifecycle.submit("t-1", payload={"q": "hi"})
    assert created is True
    assert task["state"] == TaskState.SUBMITTED.value


def test_resubmit_same_id_is_idempotent() -> None:
    lifecycle = TaskLifecycle()
    lifecycle.submit("t-1", payload={"q": "hi"})
    _, created = lifecycle.submit("t-1", payload={"q": "again"})
    assert created is False
    # the original payload is preserved, not overwritten
    assert lifecycle.get("t-1")["payload"] == {"q": "hi"}


def test_complete_and_result() -> None:
    lifecycle = TaskLifecycle()
    lifecycle.submit("t-1")
    lifecycle.complete("t-1", {"answer": 42})
    result = lifecycle.result("t-1")
    assert result is not None
    assert result["state"] == TaskState.COMPLETED.value
    assert result["result"] == {"answer": 42}


def test_fail_records_error() -> None:
    lifecycle = TaskLifecycle()
    lifecycle.submit("t-1")
    lifecycle.fail("t-1", JsonRpcError(ERROR_MOGO_DENIED, "denied"))
    result = lifecycle.result("t-1")
    assert result["state"] == TaskState.FAILED.value
    assert result["error"]["code"] == ERROR_MOGO_DENIED


def test_result_for_unknown_task_is_none() -> None:
    assert TaskLifecycle().result("missing") is None


# --- FR-2 / FR-10: inbound JSON-RPC surface --------------------------------


def _patch_auth(monkeypatch, tenant_id: str = "default"):
    """Mock _resolve_session_user on the auth module so the endpoint's local
    import picks up the fake (no DB needed)."""
    from app.api.endpoints import auth as auth_mod

    async def _fake(authorization=None):
        return {"user": {"_id": "u-test"}, "tenant_id": tenant_id}

    monkeypatch.setattr(auth_mod, "_resolve_session_user", _fake)


def test_jsonrpc_message_send_submits_task(monkeypatch):
    """POST /internal/a2a/rpc with message/send creates a task and returns
    the created flag; a replay of the same taskId returns created=False
    (FR-10 idempotency)."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint

    _patch_auth(monkeypatch)
    a2a_endpoint._lifecycle = TaskLifecycle()

    async def _call(payload):
        return await a2a_endpoint.a2a_jsonrpc(payload, authorization="Bearer test")

    result = asyncio.run(_call({"method": "message/send", "id": 1, "params": {"taskId": "task-1", "text": "hello"}}))
    assert result["result"]["created"] is True
    assert result["result"]["state"] == "working"

    # Replay the same taskId — must be idempotent.
    result2 = asyncio.run(_call({"method": "message/send", "id": 2, "params": {"taskId": "task-1"}}))
    assert result2["result"]["created"] is False


def test_jsonrpc_unknown_method_returns_method_not_found(monkeypatch):
    """POST /internal/a2a/rpc with an unsupported method returns
    ERROR_METHOD_NOT_FOUND (FR-7 error mapping)."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint
    from app.a2a.protocol import ERROR_METHOD_NOT_FOUND

    _patch_auth(monkeypatch)
    a2a_endpoint._lifecycle = TaskLifecycle()

    result = asyncio.run(a2a_endpoint.a2a_jsonrpc(
        {"method": "unknown/thing", "id": 99, "params": {}},
        authorization="Bearer test",
    ))
    assert result["error"]["code"] == ERROR_METHOD_NOT_FOUND


def test_jsonrpc_tasks_get_returns_task_state(monkeypatch):
    """POST /internal/a2a/rpc with tasks/get returns the stored task state."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint

    _patch_auth(monkeypatch)
    # B4: tasks are keyed by (tenant_id, task_id); the endpoint resolves the
    # caller tenant ("default" via _patch_auth), so seed under the same tenant.
    lifecycle = TaskLifecycle()
    lifecycle.submit("task-x", tenant_id="default", payload={"text": "test"})
    lifecycle.complete("task-x", {"answer": "ok"}, tenant_id="default")
    a2a_endpoint._lifecycle = lifecycle

    result = asyncio.run(a2a_endpoint.a2a_jsonrpc(
        {"method": "tasks/get", "id": 5, "params": {"taskId": "task-x"}},
        authorization="Bearer test",
    ))
    assert result["result"]["state"] == "completed"


def test_jsonrpc_tasks_result_returns_result_and_error(monkeypatch):
    """POST /internal/a2a/rpc with tasks/result returns the task result
    or error field (FR-10)."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint
    from app.a2a.protocol import JsonRpcError, ERROR_MOGO_DENIED

    _patch_auth(monkeypatch)
    lifecycle = TaskLifecycle()
    lifecycle.submit("ok-task", tenant_id="default")
    lifecycle.complete("ok-task", {"data": 42}, tenant_id="default")
    lifecycle.submit("bad-task", tenant_id="default")
    lifecycle.fail("bad-task", JsonRpcError(ERROR_MOGO_DENIED, "denied"), tenant_id="default")
    a2a_endpoint._lifecycle = lifecycle

    ok = asyncio.run(a2a_endpoint.a2a_jsonrpc(
        {"method": "tasks/result", "id": 1, "params": {"taskId": "ok-task"}},
        authorization="Bearer test",
    ))
    assert ok["result"]["result"] == {"data": 42}
    assert ok["result"]["error"] is None

    bad = asyncio.run(a2a_endpoint.a2a_jsonrpc(
        {"method": "tasks/result", "id": 2, "params": {"taskId": "bad-task"}},
        authorization="Bearer test",
    ))
    assert bad["result"]["error"]["code"] == ERROR_MOGO_DENIED


def test_jsonrpc_task_is_scoped_to_caller_tenant(monkeypatch):
    """B4: one tenant cannot read or replay another tenant's task state.

    Same external taskId under tenant A and tenant B must be independent:
    A's submit is not visible to B, and B's own submit does not collide
    with A's task.
    """
    import asyncio
    from app.api.endpoints import auth as auth_mod
    import app.api.endpoints.a2a as a2a_endpoint

    def _patch_tenant(tenant_id):
        async def _fake(authorization=None):
            return {"user": {"_id": "u-test"}, "tenant_id": tenant_id}
        monkeypatch.setattr(auth_mod, "_resolve_session_user", _fake)

    a2a_endpoint._lifecycle = TaskLifecycle()

    _patch_tenant("tenant-a")
    sent = asyncio.run(a2a_endpoint.a2a_jsonrpc(
        {"method": "message/send", "id": 1, "params": {"taskId": "shared-id", "text": "hi"}},
        authorization="Bearer test",
    ))
    assert sent["result"]["created"] is True

    # Tenant B has never seen this task id — lookup must miss, not leak A.
    _patch_tenant("tenant-b")
    miss = asyncio.run(a2a_endpoint.a2a_jsonrpc(
        {"method": "tasks/get", "id": 2, "params": {"taskId": "shared-id"}},
        authorization="Bearer test",
    ))
    assert miss["error"]["code"] == ERROR_INVALID_PARAMS

    # Tenant B creating the same external taskId is its own new task.
    own = asyncio.run(a2a_endpoint.a2a_jsonrpc(
        {"method": "message/send", "id": 3, "params": {"taskId": "shared-id", "text": "yo"}},
        authorization="Bearer test",
    ))
    assert own["result"]["created"] is True

    # And A's task is still its own (idempotent replay within A).
    _patch_tenant("tenant-a")
    replay = asyncio.run(a2a_endpoint.a2a_jsonrpc(
        {"method": "message/send", "id": 4, "params": {"taskId": "shared-id", "text": "hi"}},
        authorization="Bearer test",
    ))
    assert replay["result"]["created"] is False


def test_jsonrpc_invalid_params_rejected(monkeypatch):
    """POST /internal/a2a/rpc with non-dict params returns ERROR_INVALID_PARAMS."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint
    from app.a2a.protocol import ERROR_INVALID_PARAMS

    _patch_auth(monkeypatch)
    a2a_endpoint._lifecycle = TaskLifecycle()

    result = asyncio.run(a2a_endpoint.a2a_jsonrpc(
        {"method": "message/send", "id": 7, "params": "not-a-dict"},
        authorization="Bearer test",
    ))
    assert result["error"]["code"] == ERROR_INVALID_PARAMS


# --- 018 FR-12 / 012 FR-11: card built only from a2a_exposed assets -------


class _FakeCursor:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    async def to_list(self, length=None):
        return self._rows if length is None else self._rows[:length]


class _FakeColl:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    def find(self, flt: dict):
        return _FakeCursor([r for r in self._rows if self._matches(r, flt)])

    @staticmethod
    def _matches(row: dict, flt: dict) -> bool:
        for key, expected in flt.items():
            if key == "$and":
                if not all(_FakeColl._matches(row, item) for item in expected):
                    return False
            elif key == "$or":
                if not any(_FakeColl._matches(row, item) for item in expected):
                    return False
            elif isinstance(expected, dict) and "$exists" in expected:
                if (key in row) != expected["$exists"]:
                    return False
            elif row.get(key) != expected:
                return False
        return True


class _FakeDB:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    def __getitem__(self, name: str):
        assert name == "capability_assets"
        return _FakeColl(self._rows)


def test_agent_card_built_only_from_a2a_exposed_assets(monkeypatch):
    """018 FR-12: only a2a_exposed=true assets appear in the card (012 FR-11)."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint
    from fastapi import HTTPException

    _patch_auth(monkeypatch, "t1")
    monkeypatch.setattr(
        "app.core.db.get_db",
        lambda: _FakeDB([
            {"key": "tool.alpha", "display_name": "Alpha Tool", "endpoint": "/alpha",
             "tenant_id": "t1", "a2a_exposed": True},
            # NOT a2a_exposed -> must not appear.
            {"key": "tool.hidden", "display_name": "Hidden", "endpoint": "/h",
             "a2a_exposed": False},
        ]),
    )

    async def _call():
        return await a2a_endpoint.get_agent_card(
            "agent-1", authorization="Bearer test"
        )

    result = asyncio.run(_call())
    assert result["code"] == 0
    skills = result["data"]["skills"]
    assert [s["id"] for s in skills] == ["tool.alpha"]
    assert result["data"]["url"] == "/a2a/t1/agent-1"


def test_agent_card_scopes_assets_to_identity_tenant(monkeypatch):
    """AgentCard tenant comes from the caller identity, never from a client hint."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint

    _patch_auth(monkeypatch, "tenant-owner")
    monkeypatch.setattr(
        "app.core.db.get_db",
        lambda: _FakeDB([
            {"key": "tool.mine", "tenant_id": "tenant-owner", "a2a_exposed": True},
            {"key": "tool.theirs", "tenant_id": "tenant-other", "a2a_exposed": True},
            {"key": "tool.legacy", "a2a_exposed": True},
        ]),
    )

    async def _call():
        return await a2a_endpoint.get_agent_card(
            "agent-1", authorization="Bearer test"
        )

    result = asyncio.run(_call())
    assert [skill["id"] for skill in result["data"]["skills"]] == ["tool.mine"]
    assert result["data"]["url"] == "/a2a/tenant-owner/agent-1"


def test_agent_card_404_when_no_exposed_capability(monkeypatch):
    """Honest 404 when no asset is explicitly marked a2a_exposed (018 FR-12)."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint
    from fastapi import HTTPException

    _patch_auth(monkeypatch, "t1")
    monkeypatch.setattr("app.core.db.get_db", lambda: _FakeDB([]))

    async def _call():
        return await a2a_endpoint.get_agent_card(
            "agent-1", authorization="Bearer test"
        )

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(_call())
    assert exc_info.value.status_code == 404


def test_agent_card_503_when_registry_unreachable(monkeypatch):
    """Registry unreachable -> 503, never a fabricated card."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint
    from fastapi import HTTPException

    _patch_auth(monkeypatch, "t1")

    def _boom():
        raise RuntimeError("MongoDB is not initialized")

    monkeypatch.setattr("app.core.db.get_db", _boom)

    async def _call():
        return await a2a_endpoint.get_agent_card(
            "agent-1", authorization="Bearer test"
        )

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(_call())
    assert exc_info.value.status_code == 503


# --- FR-6 / T009: outbound entry point (001 gate + SSRF-safe config) ------


def test_outbound_rejects_unconfigured_agent(monkeypatch):
    """Agent URL comes only from server config; unknown agent -> 404 (SSRF)."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint
    from app.core.config import get_settings

    _patch_auth(monkeypatch)
    monkeypatch.setattr(get_settings(), "A2A_OUTBOUND_AGENTS", "")

    async def _call():
        return await a2a_endpoint.a2a_outbound(
            {"agent": "evil", "text": "hi"}, authorization="Bearer test"
        )

    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(_call())
    assert exc_info.value.status_code == 404


def test_outbound_requires_agent_and_text(monkeypatch):
    """Missing fields -> 400 before any network attempt."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint

    _patch_auth(monkeypatch)
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(a2a_endpoint.a2a_outbound({"text": ""}, authorization="Bearer test"))
    assert exc_info.value.status_code == 400


def test_outbound_gated_and_callable(monkeypatch):
    """Configured agent passes the 001 gate then dispatches (FR-6 / T009)."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint
    from app.core.config import get_settings

    _patch_auth(monkeypatch)
    monkeypatch.setattr(
        get_settings(), "A2A_OUTBOUND_AGENTS", '{"primary": "http://127.0.0.1:9/rpc"}'
    )

    gate_calls = []

    async def _fake_gate(**kwargs):
        gate_calls.append(kwargs)

    async def _fake_call(**kwargs):
        return {"agent": kwargs["agent"], "ok": True}

    import app.dsh_runtime.turn_admission as ta
    monkeypatch.setattr(ta, "run_gate_plan", _fake_gate)
    import app.a2a.outbound as ob
    monkeypatch.setattr(ob, "call_external_agent", _fake_call)

    result = asyncio.run(
        a2a_endpoint.a2a_outbound(
            {"agent": "primary", "text": "hello"}, authorization="Bearer test"
        )
    )
    assert result["code"] == 0
    assert result["data"]["agent"] == "primary"


def test_outbound_denied_maps_to_403(monkeypatch):
    """001 denial is fail-closed: PermissionError -> HTTP 403 (FR-6)."""
    import asyncio
    import app.api.endpoints.a2a as a2a_endpoint
    from app.core.config import get_settings

    _patch_auth(monkeypatch)
    monkeypatch.setattr(
        get_settings(), "A2A_OUTBOUND_AGENTS", '{"primary": "http://127.0.0.1:9/rpc"}'
    )

    import app.a2a.outbound as ob

    async def _deny(**kwargs):
        raise PermissionError("quota exceeded")

    monkeypatch.setattr(ob, "call_external_agent", _deny)

    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            a2a_endpoint.a2a_outbound(
                {"agent": "primary", "text": "hello"}, authorization="Bearer test"
            )
        )
    assert exc_info.value.status_code == 403
