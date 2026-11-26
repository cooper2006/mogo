"""066 生效侧接缝测试：同步器透传、本体过滤、建会话物化。

FR-021（工具减法）、FR-019（本体求交）、FR-005/FR-026（会话基线物化）这三处
生效点都嵌在既有长函数里，单测用最小 fake 覆盖“有偏好 / 无偏好”两条分支，
确认零回归闸门（无偏好时编译实参、检索实参与既有行为逐字一致）。
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.dsh_runtime.profile import synchronizer as synchronizer_module
from app.api.endpoints import business_index as business_index_module
from app.api.endpoints import sessions as sessions_module


# ── 1. 同步器：偏好只在“有值”时进编译实参（FR-021 / FR-025） ─────────────────


class _Profiles:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def compile_model_profile(self, **kwargs):
        self.calls.append(dict(kwargs))
        return SimpleNamespace(profile_version="v1", model_instance_id="model-a")


class _Coordinator:
    def __init__(self) -> None:
        self.restored: dict | None = None

    async def restore(self, binding):
        return dict(self.restored or binding)


def _synchronizer(monkeypatch, *, plugin_preference, blocked_tools):
    async def _scope(tenant_id, user_id, *, skill_id=None, command_id=None):
        return {}

    async def _placement(tenant_id, user_id):
        return plugin_preference

    async def _disabled(tenant_id, user_id):
        return blocked_tools

    monkeypatch.setattr(synchronizer_module, "selected_plugin_scope", _scope)
    monkeypatch.setattr(synchronizer_module, "plugin_placement", _placement)
    monkeypatch.setattr(synchronizer_module, "disabled_tools", _disabled)
    profiles = _Profiles()
    sync = synchronizer_module.ConversationProfileSynchronizer(profiles, _Coordinator())
    binding = {"profile_version": "v1", "model_instance_id": "model-a", "conversation_id": "c1"}
    result = asyncio.run(
        sync.synchronize(binding, tenant_id="tenant-a", user_id="user-a")
    )
    return profiles.calls[0], result


def test_synchronizer_omits_capability_keys_without_preferences(monkeypatch):
    call, result = _synchronizer(monkeypatch, plugin_preference=None, blocked_tools=None)
    assert "preferred_plugin_ids" not in call
    assert "disabled_tool_ids" not in call
    assert call == {
        "tenant_id": "tenant-a",
        "user_id": "user-a",
        "model_instance_id": "model-a",
    }
    assert result.changed is False


def test_synchronizer_forwards_preferences_when_present(monkeypatch):
    call, _ = _synchronizer(
        monkeypatch,
        plugin_preference=("plugin-a",),
        blocked_tools=("tool-b",),
    )
    assert call["preferred_plugin_ids"] == ("plugin-a",)
    assert call["disabled_tool_ids"] == ("tool-b",)


def test_empty_preference_tuples_are_still_forwarded(monkeypatch):
    """空集合是“有偏好但没选”的表达，必须与 None（读不到偏好）区分（FR-025）。"""
    call, _ = _synchronizer(monkeypatch, plugin_preference=(), blocked_tools=())
    assert call["preferred_plugin_ids"] == ()
    assert call["disabled_tool_ids"] == ()


# ── 2. 业务检索：本体选定子集才过滤（FR-019 / FR-020） ───────────────────────


class _SemanticIndex:
    seen: list[object] = []

    def __init__(self, db=None) -> None:  # noqa: ANN001 - 与真实契约同名
        pass

    async def semantic_search(self, query, *, tenant_id, user_id, top_n, visible_ontology_ids=None):  # noqa: ANN001
        type(self).seen.append(visible_ontology_ids)
        return []


def _search(monkeypatch, scope) -> dict:
    async def _filter(tenant_id, user_id):
        return scope

    monkeypatch.setattr(business_index_module, "ontology_filter", _filter)
    monkeypatch.setattr(business_index_module, "BusinessSemanticIndex", _SemanticIndex)
    monkeypatch.setattr("app.core.db.get_db", lambda: None)
    _SemanticIndex.seen = []
    principal = SimpleNamespace(kind="end_user", tenant_id="tenant-a", user_id="user-a")
    asyncio.run(
        business_index_module.search(
            business_index_module.SearchRequest(query="q"), principal=principal,
        )
    )
    return {"scope": _SemanticIndex.seen[0]}


def test_business_search_passes_selected_ontology_subset(monkeypatch):
    assert _search(monkeypatch, frozenset({"o1"}))["scope"] == frozenset({"o1"})


def test_business_search_keeps_014_behavior_when_scope_is_all(monkeypatch):
    assert _search(monkeypatch, None)["scope"] is None


# ── 3. 建会话：基线物化（FR-005 / FR-026） ──────────────────────────────────


class _SessionService:
    async def create_session(self, **kwargs):
        return {
            "_id": "s1",
            "user_id": kwargs["user_id"],
            "tenant_id": kwargs["tenant_id"],
            "title": kwargs["title"],
            "messages": [],
        }


def _create_session(monkeypatch):
    """直接调用建会话端点；materialize_quietly 换成记录器（其余全是既有 fake）。"""
    recorded: list[dict] = []

    async def _scope(authorization, *, claimed_user_id=None, claimed_tenant_id=None):
        return "user-a", "tenant-a"

    async def _materialize(*, tenant_id, user_id, session_id):
        recorded.append({"tenant_id": tenant_id, "user_id": user_id, "session_id": session_id})

    monkeypatch.setattr(sessions_module, "_authorized_scope", _scope)
    monkeypatch.setattr(sessions_module, "session_persistence_service", _SessionService())
    monkeypatch.setattr(sessions_module, "materialize_quietly", _materialize)
    payload = sessions_module.SessionCreate(user_id="user-a", title="New Chat")
    response = asyncio.run(sessions_module.create_session(payload=payload, authorization="Bearer t"))
    return recorded, response


def test_create_session_materializes_capability_baseline(monkeypatch):
    recorded, response = _create_session(monkeypatch)
    assert recorded == [{"tenant_id": "tenant-a", "user_id": "user-a", "session_id": "s1"}]
    assert response.data["id"] == "s1"


def test_create_session_survives_materialize_failure(monkeypatch):
    """物化失败不得影响建会话（FR-005：偏好是收窄层，不能挡住主流程）。

    这里用**真实** ``materialize_quietly``，只让底层 store 抛错，验证建会话端点
    走的确实是"静默物化"而不是裸调用。
    """
    from app.capability_preferences import baseline as baseline_module

    async def _boom(self, **kwargs):
        raise RuntimeError("preference store unavailable")

    monkeypatch.setattr(baseline_module.SessionCapabilityBaselineStore, "materialize", _boom)

    async def _scope(authorization, *, claimed_user_id=None, claimed_tenant_id=None):
        return "user-a", "tenant-a"

    monkeypatch.setattr(sessions_module, "_authorized_scope", _scope)
    monkeypatch.setattr(sessions_module, "session_persistence_service", _SessionService())
    payload = sessions_module.SessionCreate(user_id="user-a", title="New Chat")
    response = asyncio.run(sessions_module.create_session(payload=payload, authorization="Bearer t"))
    assert response.data["id"] == "s1"
