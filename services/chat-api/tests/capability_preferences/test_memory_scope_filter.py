"""067 FR-015 / FR-016：本轮记忆检索范围（memory_scope）收窄的生效侧单测。

生产实现位于 ``app/enterprise_capabilities/runtime/adapters.py`` 的
``knowledge_search``（第 124-142 行）：先由 viewer 过滤出可见集合
``raw_memories``，再按 ``context.turn_context["memory_scope"]`` 在该集合之上
**收窄**（绝不扩面），最后把 ``requested_scope`` / ``candidate_count`` 写进
``memory_trace``。

两条必须守住的语义：

1. 选 ``personal`` 时，``progressive_memory_retrieval`` 只应收到 personal 条目，
   即使 viewer 本身对 project / department 也有可见权限；
2. 无项目 / 部门身份时选对应档位是**不可达的空召回**，不得抛错（SC-005 /
   SC-007），且 trace 里仍要留下 ``requested_scope`` 供复核。

全部外部依赖（viewer 解析、MemoryStore、KG、知识问答、知识源配置）都是替身，
不连数据库、不出网。
"""

from __future__ import annotations

from typing import Any

import pytest

from app.enterprise_capabilities.runtime import adapters as adapters_module
from app.enterprise_capabilities.runtime.adapters import knowledge_search
from app.enterprise_capabilities.runtime.contracts import CapabilityExecutionContext
from app.memory import retrieval as retrieval_module
from app.memory.scope import Memory
from app.memory.viewer import MemoryViewerContext

TENANT_ID = "t1"
USER_ID = "u1"


def _context(*, memory_scope: str | None = None) -> CapabilityExecutionContext:
    turn_context: dict[str, Any] = {"knowledge_base_ids": [], "language": "zh"}
    if memory_scope is not None:
        turn_context["memory_scope"] = memory_scope
    return CapabilityExecutionContext(
        tenant_id=TENANT_ID,
        user_id=USER_ID,
        conversation_id="c1",
        kernel_session_id="ks1",
        profile_version="v1",
        action_id="a1",
        turn_context=turn_context,
    )


def _mixed_memories() -> list[Memory]:
    """各档位 2 条，且都对下面那个 viewer 可见（收窄才有可观察的效果）。"""
    personal = [
        Memory(
            content=f"personal note {index}",
            scope="personal",
            owner_id=USER_ID,
            tenant_id=TENANT_ID,
            memory_id=f"m-personal-{index}",
            l0_summary=f"personal {index}",
            l1_overview=f"personal {index}",
        )
        for index in range(2)
    ]
    project = [
        Memory(
            content=f"project note {index}",
            scope="project",
            owner_id=USER_ID,
            project_id="p1",
            project_owner_id="ownerA",
            tenant_id=TENANT_ID,
            memory_id=f"m-project-{index}",
            l0_summary=f"project {index}",
            l1_overview=f"project {index}",
        )
        for index in range(2)
    ]
    department = [
        Memory(
            content=f"department note {index}",
            scope="department",
            owner_id=USER_ID,
            department_id="d1",
            tenant_id=TENANT_ID,
            memory_id=f"m-department-{index}",
            l0_summary=f"department {index}",
            l1_overview=f"department {index}",
        )
        for index in range(2)
    ]
    return personal + project + department


def _wire(monkeypatch, memories: list[Memory], *, viewer: MemoryViewerContext) -> dict:
    """把 knowledge_search 的外部依赖全部换成替身，并记录进入检索的候选集合。"""
    seen: dict[str, Any] = {}

    async def _resolve_viewer(**kwargs):
        return viewer

    class _Store:
        async def list_for_viewer(self, **kwargs):
            # 真实 MemoryStore 已做可见性过滤；这里原样返回，让「收窄」与
            # 「可见性」两层的效果都能被区分开。
            return list(memories)

    async def _source(tenant_id):
        return {"mode": "movo", "displayName": "MOGO 知识库"}

    async def _kg(**kwargs):
        return []

    class _QA:
        async def answer(self, **kwargs):
            return {"ok": True, "usedChunks": [], "retrievedCount": 0}

    real_retrieval = retrieval_module.progressive_memory_retrieval

    def _retrieval(raw_memories, **kwargs):
        seen["memories"] = list(raw_memories)
        return real_retrieval(raw_memories, **kwargs)

    monkeypatch.setattr("app.memory.viewer.resolve_viewer_from_identity", _resolve_viewer)
    monkeypatch.setattr("app.memory.store.MemoryStore", lambda: _Store())
    monkeypatch.setattr(retrieval_module, "progressive_memory_retrieval", _retrieval)
    monkeypatch.setattr(adapters_module, "get_knowledge_source", _source)
    monkeypatch.setattr("app.knowledge_graph.rag_candidates.kg_rag_candidates", _kg)
    monkeypatch.setattr(adapters_module, "internal_knowledge_qa_service", _QA())
    return seen


def _full_viewer() -> MemoryViewerContext:
    """对三个档位都有可见范围的 viewer（收窄不是靠可见性凑出来的）。"""
    return MemoryViewerContext(
        tenant_id=TENANT_ID,
        user_id=USER_ID,
        visible_project_keys=frozenset({("p1", "ownerA")}),
        visible_department_ids=frozenset({"d1"}),
    )


@pytest.mark.asyncio
async def test_personal_scope_excludes_project_and_department(monkeypatch):
    viewer = _full_viewer()
    memories = _mixed_memories()
    seen = _wire(monkeypatch, memories, viewer=viewer)

    payload = await knowledge_search({"query": "note"}, _context(memory_scope="personal"))
    entered = seen["memories"]

    # 收窄确实发生：只有 personal 条目进入 progressive_memory_retrieval。
    assert entered, "personal 档位下必须有可见候选进入检索"
    assert {memory.scope for memory in entered} == {"personal"}
    assert sorted(memory.memory_id for memory in entered) == [
        "m-personal-0",
        "m-personal-1",
    ]

    # 候选与可观测字段同源。
    assert {item["scope"] for item in payload["memory_candidates"]} == {"personal"}
    trace = payload["memory_retrieval_trace"]
    assert trace["requested_scope"] == "personal"
    assert trace["candidate_count"] == len(payload["memory_candidates"]) == 2

    # 对照组：未声明档位时不收窄（三个档位都进来），证明确实是档位在起作用。
    await knowledge_search({"query": "note"}, _context())
    assert {memory.scope for memory in seen["memories"]} == {
        "personal",
        "project",
        "department",
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("requested_scope", ["project", "department"])
async def test_scope_without_project_identity_is_empty_and_never_raises(
    monkeypatch, requested_scope
):
    # 无项目 / 部门身份：viewer 的两个可见集合都是空的。
    viewer = MemoryViewerContext(tenant_id=TENANT_ID, user_id=USER_ID)
    memories = _mixed_memories()
    seen = _wire(monkeypatch, memories, viewer=viewer)

    payload = await knowledge_search({"query": "note"}, _context(memory_scope=requested_scope))

    # 档位收窄先发生（只该档位进入检索）……
    assert {memory.scope for memory in seen["memories"]} == {requested_scope}
    # ……但 viewer 对该档位没有任何可见范围，结果是空召回而不是报错。
    assert "memory_candidates" not in payload
    assert payload["success"] is True
    assert payload["retrieval_status"] == "empty"

    trace = payload["memory_retrieval_trace"]
    assert trace["requested_scope"] == requested_scope
    assert trace["candidate_count"] == 0
    assert trace["candidates"] == []
    # 被可见性挡下的条目要能在 trace 里复核（不是静默消失）。
    assert {entry["reason"] for entry in trace["skipped"]} == {"scope_invisible"}
