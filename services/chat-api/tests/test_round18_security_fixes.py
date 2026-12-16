"""Round 18: plugin UI proxy path safety, personal launch capability, global sweep."""

from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException

from app.api.endpoints import dsh_plugins, knowledge_sources, orchestration_runs
from app.api.endpoints import organization_resources, personal_knowledge, portal, sessions
from app.api.principal import ApiPrincipal
from app.dsh_runtime.plugin_ui.service import _safe_plugin_subpath


def test_safe_plugin_subpath_rejects_traversal_and_quotes_segments() -> None:
    assert _safe_plugin_subpath("assets/app.js") == "assets/app.js"
    assert _safe_plugin_subpath("a?tenantId=other") == "a%3FtenantId%3Dother"
    assert _safe_plugin_subpath("100%25/dir") == "100%2525/dir"
    for path in ("", "/etc/passwd", "../admin", "a/../b", "a/./b", "a\\b"):
        with pytest.raises(HTTPException) as exc:
            _safe_plugin_subpath(path)
        assert exc.value.status_code == 400
        assert exc.value.detail == "plugin_ui_path_invalid"


def test_launch_plugin_ui_requires_plugin_runtime_capability(monkeypatch) -> None:
    async def deny(*_args, **_kwargs):
        raise HTTPException(status_code=403, detail="plugin_runtime_access_denied")

    monkeypatch.setattr(dsh_plugins, "_require_personal_execution", deny)
    principal = ApiPrincipal(kind="end_user", tenant_id="tenant-a", user_id="user-a")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(dsh_plugins.launch_plugin_ui("plugin-1", None, principal))
    assert exc.value.status_code == 403
    assert exc.value.detail == "plugin_runtime_access_denied"


def test_recovery_sweep_is_admin_service_only(monkeypatch) -> None:
    calls: list[str] = []

    class _Driver:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def recovery_sweep(self):
            calls.append("swept")
            return {"swept": 1}

    monkeypatch.setattr(orchestration_runs, "RunDriver", _Driver)
    monkeypatch.setattr(orchestration_runs, "_store", lambda: object())

    with pytest.raises(HTTPException) as exc:
        asyncio.run(orchestration_runs.recovery_sweep(
            ApiPrincipal(kind="end_user", tenant_id="tenant-a", user_id="user-a")
        ))
    assert exc.value.status_code == 403
    assert calls == []

    result = asyncio.run(orchestration_runs.recovery_sweep(
        ApiPrincipal(kind="admin_service", tenant_id="tenant-a")
    ))
    assert result.data == {"swept": 1}
    assert calls == ["swept"]


class _Cursor:
    def __init__(self, documents):
        self._documents = documents
        self._limit = None

    def sort(self, *_args, **_kwargs):
        return self

    def hint(self, *_args, **_kwargs):
        return self

    def limit(self, value: int):
        self._limit = value
        return self

    def __aiter__(self):
        documents = self._documents
        if self._limit is not None:
            documents = documents[: self._limit]
        self._iterator = iter(documents)
        return self

    async def __anext__(self):
        try:
            return next(self._iterator)
        except StopIteration:
            raise StopAsyncIteration from None


class _SessionsCollection:
    def __init__(self, documents):
        self._documents = documents

    def find(self, *_args, **_kwargs):
        return _Cursor(self._documents)


class _Db:
    def __init__(self, documents):
        self.chat_sessions = _SessionsCollection(documents)


def test_unpaged_session_list_requires_pagination_past_cap(monkeypatch) -> None:
    async def authorized(*_args, **_kwargs):
        return "user-a", "tenant-a"

    monkeypatch.setattr(sessions, "_authorized_scope", authorized)
    monkeypatch.setattr(
        sessions,
        "get_db",
        lambda: _Db([{"_id": f"session-{i}"} for i in range(sessions.MAX_UNPAGED_SESSIONS + 1)]),
    )
    with pytest.raises(HTTPException) as exc:
        asyncio.run(sessions.list_sessions(
            user_id="user-a",
            tenant_id="tenant-a",
            scope="owner",
            paged=False,
            limit=30,
            offset=0,
            authorization="Bearer token",
        ))
    assert exc.value.status_code == 413
    assert exc.value.detail == "session_list_requires_pagination"


def test_shared_session_participant_scan_is_bounded(monkeypatch) -> None:
    async def authorized(*_args, **_kwargs):
        return "user-a", "tenant-a"

    class _Participants:
        def __init__(self, _db):
            pass

        async def list_for_user(self, *_args, limit, offset, **_kwargs):
            return [
                {"conversation_id": f"conversation-{offset + i}", "last_read_seq": 0}
                for i in range(limit)
            ]

    monkeypatch.setattr(sessions, "_authorized_scope", authorized)
    monkeypatch.setattr(sessions, "SessionParticipantsRepository", _Participants)
    monkeypatch.setattr(sessions, "MAX_SHARED_SESSION_PARTICIPANTS", 3)
    monkeypatch.setattr(sessions, "get_db", lambda: _Db([]))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(sessions.list_sessions(
            user_id="user-a",
            tenant_id="tenant-a",
            scope="shared",
            paged=False,
            limit=30,
            offset=0,
            authorization="Bearer token",
        ))
    assert exc.value.status_code == 413
    assert exc.value.detail == "shared_session_list_too_large"


@pytest.mark.parametrize(("module", "endpoint_name"), [
    (knowledge_sources, "list_organization_documents"),
    (organization_resources, "list_organization_skills_catalog"),
    (organization_resources, "list_organization_tools_catalog"),
    (organization_resources, "list_organization_models_catalog"),
    (personal_knowledge, "list_resources"),
    (personal_knowledge, "list_selectable_resources"),
    (portal, "get_catalog"),
    (portal, "get_my_requests"),
])
def test_chat_page_query_has_upper_bound(module, endpoint_name: str) -> None:
    route = next(
        route for route in module.router.routes
        if getattr(getattr(route, "endpoint", None), "__name__", "") == endpoint_name
    )
    param = next(p for p in route.dependant.query_params if p.name == "page")
    assert any(getattr(m, "le", None) == 200 for m in param.field_info.metadata)
