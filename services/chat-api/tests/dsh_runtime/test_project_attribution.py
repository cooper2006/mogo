"""T014 (FR-005/006): 模型网关调用产生的 token_usage_logs 行必须携带 project_id / user_id。

构造一次完整的 ModelGatewayService.generate() 调用（走 _configured_client 路径），
断言 InstrumentedLLMClient 提交的记录中 project_id 和 user_id 非空；
未绑定会话（无 kernel binding）落 "default"。
"""

from __future__ import annotations

import asyncio
from typing import Any, AsyncGenerator
from unittest.mock import AsyncMock, patch

from app.dsh_runtime.model_gateway.project_id import ProjectIdResolver
from app.dsh_runtime.model_gateway.service import ModelGatewayRequest, ModelGatewayService
from app.dsh_runtime.model_gateway.token import ModelGatewayTokenService
from app.llm.types import LLMResponse, Message, Role


def _make_request(session_id: str = "dsh-attr-test") -> ModelGatewayRequest:
    return ModelGatewayRequest(
        profileVersion="profile-a",
        modelInstanceId="model-a",
        provider="askai-model-gateway",
        model="test-model",
        sessionId=session_id,
        messages=[{"role": "user", "content": "hello"}],
    )


def _make_claims() -> "ModelGatewayClaims":
    tokens = ModelGatewayTokenService("attr-test-secret")
    return tokens.verify(
        tokens.issue(
            tenant_id="tenant-a",
            user_id="user-a",
            profile_version="profile-a",
            model_instance_id="model-a",
        )
    )


class _FakeBindings:
    def __init__(self, source_workspace_id: str | None = "proj-attr") -> None:
        self._doc: dict | None = None
        if source_workspace_id is not None:
            self._doc = {"source_workspace_id": source_workspace_id}

    async def by_kernel_session(
        self, kernel_session_id: str, *, tenant_id: str, user_id: str
    ) -> dict | None:
        return self._doc


class _FakeBindingsWithConversation(_FakeBindings):
    """Web-path binding: no ``source_workspace_id``, but a conversation id.

    The web path creates its kernel binding through
    ``RuntimeCoordinator.create_binding`` without ``source_workspace_id``,
    so the binding row cannot answer the project on its own -- the session's
    ``chat_sessions.project_id`` has to.
    """

    def __init__(self, conversation_id: str = "conv-web-1") -> None:
        super().__init__(source_workspace_id=None)
        self._doc = {"conversation_id": conversation_id, "source_workspace_id": None}


class _FakeConversations:
    def __init__(self, project_id: str = "web-project-mypro") -> None:
        self._project_id = project_id

    async def owned(
        self, conversation_id: str, *, tenant_id: str, user_id: str
    ) -> dict[str, Any]:
        return {
            "_id": conversation_id,
            "tenant_id": tenant_id,
            "user_id": user_id,
            "project_id": self._project_id,
        }


class _FakeInner:
    async def ainvoke(self, messages, **kwargs) -> LLMResponse:
        return LLMResponse(
            message=Message(role=Role.ASSISTANT, content="done"),
            usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        )

    async def astream(self, messages, **kwargs) -> AsyncGenerator[LLMResponse, None]:
        yield LLMResponse(
            message=Message(role=Role.ASSISTANT, content="done"),
            usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        )

    async def ainvoke_structured(self, messages, schema, **kwargs):
        return schema()

    def consume_invocation_record(self) -> dict[str, Any] | None:
        return {}


def test_gateway_call_records_project_id_and_user_id(monkeypatch) -> None:
    """绑定存在的会话：token_usage_logs 行的 project_id 和 user_id 非空。"""
    asyncio.run(_test_records_project_and_user(monkeypatch))


async def _test_records_project_and_user(monkeypatch) -> None:
    captured: list[Any] = []
    async def fake_submit(record):
        captured.append(record)
        return True

    monkeypatch.setattr(
        "app.infrastructure.runtime_services.token_usage_dispatcher.submit",
        fake_submit,
    )

    bindings = _FakeBindings("proj-attr")
    resolver = ProjectIdResolver(bindings)

    with patch(
        "app.dsh_runtime.model_gateway.service.get_llm_client_by_model_id",
    ) as mock_factory:
        from app.llm.instrumented_client import InstrumentedLLMClient

        async def create_client(model_instance_id, **kwargs):
            output_spec = kwargs.get("output_spec", {})
            return InstrumentedLLMClient(
                _FakeInner(),
                model_name="test-model",
                model_id=model_instance_id,
                output_spec=output_spec,
            )

        mock_factory.side_effect = create_client

        service = ModelGatewayService(project_resolver=resolver)
        response = await service.generate(_make_request(), _make_claims())
        assert response.text == "done"

    assert len(captured) == 1
    record = captured[0]
    assert record.user_id == "user-a", f"user_id missing: {record}"
    assert record.project_id == "proj-attr", f"project_id wrong: {record}"


def test_gateway_call_unbound_session_records_default_project(monkeypatch) -> None:
    """未绑定会话（无 kernel binding）：project_id 落 "default"。"""
    asyncio.run(_test_unbound_default(monkeypatch))


async def _test_unbound_default(monkeypatch) -> None:
    captured: list[Any] = []
    async def fake_submit(record):
        captured.append(record)
        return True

    monkeypatch.setattr(
        "app.infrastructure.runtime_services.token_usage_dispatcher.submit",
        fake_submit,
    )

    bindings = _FakeBindings(None)  # 无绑定
    resolver = ProjectIdResolver(bindings)

    with patch(
        "app.dsh_runtime.model_gateway.service.get_llm_client_by_model_id",
    ) as mock_factory:
        from app.llm.instrumented_client import InstrumentedLLMClient

        async def create_client(model_instance_id, **kwargs):
            output_spec = kwargs.get("output_spec", {})
            return InstrumentedLLMClient(
                _FakeInner(),
                model_name="test-model",
                model_id=model_instance_id,
                output_spec=output_spec,
            )

        mock_factory.side_effect = create_client

        service = ModelGatewayService(project_resolver=resolver)
        response = await service.generate(_make_request(), _make_claims())
        assert response.text == "done"

    assert len(captured) == 1
    record = captured[0]
    assert record.user_id == "user-a"
    assert record.project_id == "default", f"unbound session should record 'default': {record}"


def test_web_binding_without_source_workspace_falls_back_to_session_project(
    monkeypatch,
) -> None:
    """Web 绑定（无 source_workspace_id）→ 用量行取会话自身的 project_id。

    回归用例：web 会话的绑定行不写 source_workspace_id，此前解析器直接回退
    "default"，导致驾驶舱「项目」维度显示 default 而非真实项目名
    （如 myPro）。会话的 ``chat_sessions.project_id`` 是权威归属。
    """
    asyncio.run(_test_web_binding_uses_session_project(monkeypatch))


async def _test_web_binding_uses_session_project(monkeypatch) -> None:
    captured: list[Any] = []
    async def fake_submit(record):
        captured.append(record)
        return True

    monkeypatch.setattr(
        "app.infrastructure.runtime_services.token_usage_dispatcher.submit",
        fake_submit,
    )

    bindings = _FakeBindingsWithConversation("conv-web-1")
    resolver = ProjectIdResolver(bindings, conversations=_FakeConversations())

    with patch(
        "app.dsh_runtime.model_gateway.service.get_llm_client_by_model_id",
    ) as mock_factory:
        from app.llm.instrumented_client import InstrumentedLLMClient

        async def create_client(model_instance_id, **kwargs):
            output_spec = kwargs.get("output_spec", {})
            return InstrumentedLLMClient(
                _FakeInner(),
                model_name="test-model",
                model_id=model_instance_id,
                output_spec=output_spec,
            )

        mock_factory.side_effect = create_client

        service = ModelGatewayService(project_resolver=resolver)
        response = await service.generate(_make_request(), _make_claims())
        assert response.text == "done"

    assert len(captured) == 1
    record = captured[0]
    assert record.project_id == "web-project-mypro", (
        f"web binding must resolve the session's real project: {record}"
    )


def test_binding_source_workspace_id_wins_over_session_project(monkeypatch) -> None:
    """绑定行的 source_workspace_id 优先于会话 project_id（desktop 路径）。"""
    asyncio.run(_test_binding_source_workspace_wins(monkeypatch))


async def _test_binding_source_workspace_wins(monkeypatch) -> None:
    bindings = _FakeBindings("proj-from-binding")
    conversations = _FakeConversations("web-project-mypro")
    resolver = ProjectIdResolver(bindings, conversations=conversations)

    resolved = await resolver.resolve(
        "dsh-attr-test", tenant_id="tenant-a", user_id="user-a"
    )
    assert resolved == "proj-from-binding", (
        f"binding source_workspace_id must stay authoritative: {resolved}"
    )

