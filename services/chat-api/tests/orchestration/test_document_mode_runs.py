"""文档级非 graph 模式经 RunDriver 发起（D3 修复 2026-11-19）。

回归背景：``RunDriver.start`` 曾无条件要求 ``mode == "graph"``，使 044 的
``round_robin`` / ``debate`` 与 052 的 ``team`` 文档级运行经
``POST /orchestration-runs`` 一律 422，且错误信息误提 human_approval。
修复后：

* 无审批节点的非 graph 文档走 ``dispatch.execute_orchestration``，运行照常落
  ``orchestration_runs``，结果折叠为 ``outcomes.__document__``；
* 含审批节点的非 graph 文档仍在加载期 fail-closed（050 R-9 不放松）；
* 文档级执行失败（候选全失败 / 团队失败）→ 运行 status=failed。

使用内存假 db（fixtures.memory_db），runner 为纯函数假实现，不触真实模型。
"""

from __future__ import annotations

import asyncio

import pytest

from app.governance.approval_runtime import ApprovalRuntime
from app.orchestration.human_approval import RunDriver
from app.orchestration.loader import OrchestrationLoadError, load_orchestration_document
from app.orchestration.run_store import RunStore
from tests.orchestration.fixtures.memory_db import FakeDatabase


def _driver(db: FakeDatabase | None = None) -> RunDriver:
    return RunDriver(
        RunStore(db or FakeDatabase("orchestration_runs", "end_users")),
        approval_runtime=ApprovalRuntime(),
    )


def _round_robin_doc() -> dict:
    return {
        "orchestration": {"id": "rr-doc", "version": "1", "mode": "round_robin", "select": "highest_score"},
        "nodes": [
            {"id": "a", "payload": {}},
            {"id": "b", "payload": {}},
        ],
        "edges": [],
    }


def _team_doc() -> dict:
    return {
        "orchestration": {"id": "team-doc", "version": "1", "mode": "team", "leader": "leader"},
        "nodes": [
            {"id": "leader", "payload": {}},
            {"id": "m1", "payload": {}},
        ],
        "edges": [],
    }


def test_round_robin_document_run_completes():
    """文档级 round_robin：候选并发执行、择优落 __document__，run completed。"""

    async def scenario():
        async def runner(node, ctx):
            return {"score": 0.9 if node.id == "a" else 0.4, "text": f"out-{node.id}"}

        run = await _driver().start(
            document=_round_robin_doc(), tenant_id="t1", user_id="u1", runner=runner
        )
        assert run["status"] == "completed"
        outcome = run["outcomes"]["__document__"]
        assert outcome["node_id"] == "__document__"
        assert outcome["state"] == "completed"
        # SelectionResult.as_payload() 的可解释字段：选中 a、策略与候选清单。
        assert outcome["output"]["chosen"] == "a"
        assert outcome["output"]["strategy"] == "highest_score"
        assert {item["label"] for item in outcome["output"]["candidates"]} == {"a", "b"}

    asyncio.run(scenario())


def test_team_document_run_completes():
    """文档级 team：leader 拆解 + 成员执行，run completed 且事件可查。"""

    async def scenario():
        async def runner(node, ctx):
            if node.id == "leader":
                if "review" in ctx:
                    return {"verdict": "accept"}
                return {"assignments": {"m1": {"task": "a"}}}
            return {"member": node.id, "output": "done"}

        run = await _driver().start(
            document=_team_doc(), tenant_id="t1", user_id="u1", runner=runner
        )
        assert run["status"] == "completed"
        outcome = run["outcomes"]["__document__"]
        assert outcome["state"] == "completed"
        assert outcome["output"]["ok"] is True
        assert any(event.get("event", "").startswith("run.") for event in run["events"])

    asyncio.run(scenario())


def test_document_mode_all_candidates_failing_marks_run_failed():
    """文档级 round_robin 候选全失败 → chosen 为空 → 运行 failed（不假成功）。"""

    async def scenario():
        async def runner(node, ctx):
            raise RuntimeError(f"boom-{node.id}")

        run = await _driver().start(
            document=_round_robin_doc(), tenant_id="t1", user_id="u1", runner=runner
        )
        assert run["status"] == "failed"
        assert run["outcomes"]["__document__"]["state"] == "failed"

    asyncio.run(scenario())


def test_non_graph_with_approval_node_still_fail_closed():
    """050 R-9 不放松：非 graph 文档声明审批节点仍在加载期拒绝。"""

    async def scenario():
        doc = _team_doc()
        doc["nodes"].append({"id": "approve", "type": "human_approval", "approver": "u1"})
        with pytest.raises(OrchestrationLoadError, match="human_approval"):
            await _driver().start(
                document=doc, tenant_id="t1", user_id="u1",
                runner=lambda node, ctx: _noop(),
            )

    async def _noop():
        return {}

    asyncio.run(scenario())


def test_loader_allows_approval_free_non_graph_documents():
    """loader 与 RunDriver 条件对齐：无审批节点的非 graph 文档照常加载。"""

    loaded = load_orchestration_document(_round_robin_doc())
    assert loaded.mode == "round_robin"
