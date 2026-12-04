from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

from app.core.ids import new_backend_id
from app.dsh_runtime.chat_service import DshChatService, PreparedTurn
from app.dsh_runtime.turn_admission import TurnSkillSelection
from app.scheduled_tasks.dsh_execution import ScheduledDshExecution
from app.scheduled_tasks.runner import ScheduledChatRunner


CHAT_API_ROOT = Path(__file__).parents[2]
REPOSITORY_ROOT = CHAT_API_ROOT.parents[1]


def test_every_formal_frontend_chat_turn_uses_the_dsh_endpoint() -> None:
    source = (
        REPOSITORY_ROOT / "apps" / "user-web" / "src" / "composables" / "useChatStream.ts"
    ).read_text(encoding="utf-8")
    # 025：前端统一写 /api/v1，旧 /api/* 只靠 legacy 中间件重定向，不该再由前端主动命中。
    assert "'/askai-api/api/v1/chat/completions'" in source
    assert "'/askai-api/api/chat/completions'" not in source
    assert "/legacy" not in source
    assert "/execution-v3/run" not in source


def test_production_router_and_scheduler_do_not_register_legacy_agent_execution() -> None:
    main = (CHAT_API_ROOT / "app" / "main.py").read_text(encoding="utf-8")
    assert "app.include_router(dsh_chat.router" in main
    assert "app.include_router(chat.router" not in main

    scheduled_sources = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (CHAT_API_ROOT / "app" / "scheduled_tasks").glob("*.py")
    )
    forbidden = (
        "chat_pipeline_service",
        "TaskGraphRuntimeOrchestrator",
        "run_knowledge_qa_runtime_stream",
        "app.runtime.graph",
        "app.pipeline.planner",
        "app.skillsystem",
    )
    assert not any(item in scheduled_sources for item in forbidden)
    assert "dsh_runtime_application" in scheduled_sources

    task_routes = (CHAT_API_ROOT / "app" / "api" / "endpoints" / "tasks.py").read_text(
        encoding="utf-8"
    )
    assert "app.runtime.contracts.task_graph" not in task_routes
    assert "app.runtime.runtime_services" not in task_routes
    assert '@router.post("/action/resume")' not in task_routes
    assert '@router.get("/tasks/{run_id}/execution-view")' not in task_routes
    assert "_start_chat_completions" in task_routes


def test_workflow_skill_is_adaptive_and_never_compiles_a_task_graph() -> None:
    source = (
        CHAT_API_ROOT / "app" / "dsh_runtime" / "profile" / "skills" / "workflow.py"
    ).read_text(encoding="utf-8")
    assert "供 DSH Agent Loop 使用的自适应 Skill" in source
    assert "不是固定图执行计划" in source
    assert "TaskGraph(" not in source


class _Collection:
    def __init__(self) -> None:
        self.updates: list[tuple[dict, dict]] = []

    async def update_one(self, query, update):
        self.updates.append((query, update))
        return SimpleNamespace(modified_count=1)


class _Database:
    def __init__(self) -> None:
        self.chat_sessions = _Collection()
        self.chat_messages = _Collection()
        self.collections: dict[str, _Collection] = {}

    def __getitem__(self, name: str) -> _Collection:
        return self.collections.setdefault(name, _Collection())


class _ScheduledChat:
    def __init__(self, conversation_id: str) -> None:
        self.conversation_id = conversation_id
        self.calls: list[dict] = []

    async def prepare_turn(self, **kwargs):
        self.calls.append(kwargs)
        return PreparedTurn(
            conversation_id=self.conversation_id,
            message_id="msg-scheduled",
            binding_id="binding-scheduled",
        )

    async def wait_turn(self, message_id: str) -> str:
        assert message_id == "msg-scheduled"
        await asyncio.sleep(0)
        return "completed"




def test_new_per_run_schedule_defers_conversation_creation_to_dsh() -> None:
    async def run() -> None:
        runner = ScheduledChatRunner()
        conversation_id, title = await runner._resolve_target(
            {
                "session_mode": "new_per_run",
                "timezone": "Asia/Shanghai",
                "name": "日报",
                "session_title_template": "{name} · {date}",
            },
            {"scheduled_for": __import__("datetime").datetime(2026, 8, 25, 1, 0)},
            tenant_id="tenant-a",
            user_id="user-a",
        )
        assert conversation_id is None
        assert title == "日报 · 2026-08-25"

    asyncio.run(run())


