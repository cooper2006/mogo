"""Translate DSH model calls to ASKAI's existing configured-model clients."""

from __future__ import annotations
from app.infrastructure.observability.config import log_print

from collections.abc import AsyncIterator, Awaitable, Callable
import logging
import re
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from app.llm.base import BaseLLMClient
from app.llm.stream_metrics import StreamMetrics
from app.memory.context import with_reference
from app.llm.configured_models import (
    ModelConfigError,
    build_llm_client_from_config,
    get_llm_client_by_model_id,
    get_model_config,
)
from app.llm.types import Message, Role

from .context_guard import check_tool_budget, input_budget, is_context_overflow
from .message_compat import collect_tool_images, normalize_tool_history
from .project_id import ProjectIdResolver
from .reasoning import resolve_turn_config
from .stream_guard import EmptyModelStreamError, nonempty_model_stream
from .token import ModelGatewayClaims
from .tool_diagnostics import log_tool_error, log_tool_offer, log_tool_result
from .tool_schema import to_openai_chat_tools
from .tool_visibility import visible_tools

logger = logging.getLogger(__name__)


MAX_MAX_TOKENS = 1_000_000


class ModelGatewayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profileVersion: str = Field(min_length=1)
    modelInstanceId: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    system: str | None = None
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]] | None = None
    maxTokens: int | None = Field(default=None, ge=1, le=MAX_MAX_TOKENS)
    sessionId: str | None = None
    # 046+：runtime-host（himovo 移植）在新契约中携带 knowledge QA 开关。
    # chat-api 侧知识检索语义尚未接线，先接受该字段保证旧/新客户端契约兼容
    # （extra="forbid" 会拒绝未知字段导致 422）；语义落地后再消费。
    knowledgeQaEnabled: bool | None = None
    imageRefs: bool = False
    _input_budget: int = PrivateAttr(default=0)
    _project_id: str = PrivateAttr(default="")


class ModelGatewayResponse(BaseModel):
    text: str
    usage: dict[str, int] = Field(default_factory=dict)
    model_instance_id: str
    model_name: str


class ModelGatewayFailure(RuntimeError):
    def __init__(self, code: str, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


ClientFactory = Callable[
    [str, str, ModelGatewayRequest, ModelGatewayClaims], Awaitable[BaseLLMClient]
]


class ModelGatewayService:
    def __init__(
        self,
        client_factory: ClientFactory | None = None,
        *,
        project_resolver: ProjectIdResolver | None = None,
    ) -> None:
        self._client_factory = client_factory or self._configured_client
        self._project_resolver = project_resolver

    async def generate(
        self,
        request: ModelGatewayRequest,
        claims: ModelGatewayClaims,
    ) -> ModelGatewayResponse:
        self._validate_scope(request, claims)
        request._project_id = await self._project_id(request, claims)
        try:
            client = await self._client_factory(
                claims.model_instance_id, claims.tenant_id, request, claims
            )
            messages = self._messages(request)
            kwargs: dict[str, Any] = {}
            if request.maxTokens:
                kwargs["max_tokens"] = request.maxTokens
            knowledge_only = bool(request.knowledgeQaEnabled)
            tools = await visible_tools(
                request.tools, session_id=request.sessionId or "", tenant_id=claims.tenant_id,
                messages=request.messages, knowledge_only=knowledge_only,
            )
            if tools:
                kwargs["tools"] = to_openai_chat_tools(tools)
                kwargs["tool_choice"] = "auto"
            log_tool_offer(session_id=request.sessionId or "", profile_version=request.profileVersion,
                           model_id=request.modelInstanceId, model_name=request.model,
                           incoming=request.tools, visible=tools, knowledge_only=knowledge_only)
            messages = await with_reference(request, claims, messages)
            check_tool_budget(messages, kwargs.get("tools"), request._input_budget)
            response = await client.ainvoke(messages, **kwargs)
        except ModelConfigError as exc:
            raise ModelGatewayFailure(
                "model_configuration_invalid",
                self._safe_message(exc),
                retryable=False,
            ) from exc
        except Exception as exc:
            code, retryable = self._classify_provider_failure(exc)
            raise ModelGatewayFailure(code, self._safe_message(exc), retryable=retryable) from exc
        content = response.content
        text = content if isinstance(content, str) else str(content or "")
        usage = self._usage(response.usage or {})
        return ModelGatewayResponse(
            text=text,
            usage=usage,
            model_instance_id=claims.model_instance_id,
            model_name=request.model,
        )

    async def stream(
        self,
        request: ModelGatewayRequest,
        claims: ModelGatewayClaims,
    ) -> AsyncIterator[dict[str, Any]]:
        """Prepare an authenticated provider stream and expose incremental chunks."""
        self._validate_scope(request, claims)
        metrics = StreamMetrics(request.sessionId, request.model)
        try:
            events = await self._prepare_stream(request, claims, metrics)
        except Exception:
            metrics.log("prepare_error")
            raise
        metrics.mark("prepared_ms")
        return metrics.observe(events)

    async def _prepare_stream(
        self, request: ModelGatewayRequest, claims: ModelGatewayClaims, metrics: StreamMetrics,
    ) -> AsyncIterator[dict[str, Any]]:
        request._project_id = await self._project_id(request, claims)
        try:
            client = await self._client_factory(
                claims.model_instance_id, claims.tenant_id, request, claims
            )
        except ModelConfigError as exc:
            raise ModelGatewayFailure(
                "model_configuration_invalid", self._safe_message(exc), retryable=False
            ) from exc
        except Exception as exc:
            code, retryable = self._classify_provider_failure(exc)
            raise ModelGatewayFailure(code, self._safe_message(exc), retryable=retryable) from exc


        messages = self._messages(request)
        kwargs: dict[str, Any] = {}
        if request.maxTokens:
            kwargs["max_tokens"] = request.maxTokens
        knowledge_only = bool(request.knowledgeQaEnabled)
        tools = await visible_tools(
            request.tools, session_id=request.sessionId or "", tenant_id=claims.tenant_id,
            messages=request.messages, knowledge_only=knowledge_only,
        )
        if tools:
            kwargs["tools"] = to_openai_chat_tools(tools)
            kwargs["tool_choice"] = "auto"
        log_tool_offer(session_id=request.sessionId or "", profile_version=request.profileVersion,
                       model_id=request.modelInstanceId, model_name=request.model,
                       incoming=request.tools, visible=tools, knowledge_only=knowledge_only)
        messages = await with_reference(request, claims, messages)

        async def iterator() -> AsyncIterator[dict[str, Any]]:
            usage: dict[str, int] = {}
            tool_calls: dict[int, dict[str, str]] = {}
            raw_count = 0
            saw_text = False
            try:
                check_tool_budget(messages, kwargs.get("tools"), request._input_budget)
                async for chunk in nonempty_model_stream(client, messages, kwargs, model=request.model, metrics=metrics):
                    content = chunk.content
                    text = content if isinstance(content, str) else str(content or "")
                    if text:
                        saw_text = True
                        yield {"type": "text-delta", "text": text}
                    for raw_call in list(chunk.tool_calls or []):
                        if not isinstance(raw_call, dict):
                            continue
                        raw_count += 1
                        index = int(raw_call.get("index") or 0)
                        current = tool_calls.setdefault(index, {"id": "", "name": "", "arguments": ""})
                        current["id"] = str(raw_call.get("id") or current["id"])
                        current["name"] = str(raw_call.get("name") or (raw_call.get("function") or {}).get("name") or current["name"])
                        if "arguments" in raw_call:
                            current["arguments"] = str(raw_call.get("arguments") or "{}")
                        else:
                            current["arguments"] += str(raw_call.get("arguments_delta") or "")
                    if chunk.usage:
                        usage = self._usage(chunk.usage)
                valid_calls = [tool_calls[index] for index in sorted(tool_calls)
                               if tool_calls[index]["id"] and tool_calls[index]["name"]]
                incomplete_calls = [tool_calls[index] for index in sorted(tool_calls)
                                    if not tool_calls[index]["id"] or not tool_calls[index]["name"]]
                log_tool_result(session_id=request.sessionId or "", model_id=request.modelInstanceId,
                                saw_text=saw_text, raw_count=raw_count, calls=valid_calls,
                                incomplete_calls=incomplete_calls)
                if not saw_text and not valid_calls:
                    raise EmptyModelStreamError("Model returned no usable text or tool calls")
                for call in valid_calls:
                    yield {"type": "tool-call", **call}
                if usage:
                    yield {"type": "usage", "usage": usage}
                yield {"type": "finish", "reason": {"kind": "tool-calls" if valid_calls else "stop"}}
            except Exception as exc:
                log_print(f"[dsh_runtime.model_gateway.service.iterator] suppressed {type(exc).__name__}: {exc}", flush=True)
                code, retryable = (
                    ("empty_model_response", True)
                    if isinstance(exc, EmptyModelStreamError)
                    else self._classify_provider_failure(exc)
                )
                # Tool fragments are buffered here, so the Host cannot detect them.
                if (saw_text or raw_count) and code in {"model_transport", "model_timeout"}:
                    retryable = False
                log_tool_error(session_id=request.sessionId or "", model_id=request.modelInstanceId, code=code)
                yield {
                    "type": "error",
                    "error": {
                        "code": code,
                        "message": self._safe_message(exc),
                        "retryable": retryable,
                    },
                }

        return iterator()

    async def _project_id(self, request: ModelGatewayRequest, claims: ModelGatewayClaims) -> str:
        """FR-006: 网关按 sessionId 反查 project_id；无 resolver 时返回空串（不写键）。"""
        if self._project_resolver is None or not request.sessionId:
            return ""
        return await self._project_resolver.resolve(
            request.sessionId,
            tenant_id=claims.tenant_id,
            user_id=claims.user_id,
        )

    @staticmethod
    async def _configured_client(
        model_instance_id: str,
        tenant_id: str,
        request: ModelGatewayRequest,
        actor: ModelGatewayClaims | str,
    ) -> BaseLLMClient:
        # 007：走 get_llm_client_by_model_id，自动包含 wrap_resilient 与 fallback；
        # user_id 经 claims 传入（FR-006），由配额层独立校验而非跳过；
        # project_id 由 ProjectIdResolver 按 sessionId 反查权威绑定（FR-006），
        # 绝不采用请求体上报的 workspace id（由 generate/stream 解析后写入 request）。
        # ``actor`` 兼容 claims 与裸 user_id：上游按 user_id 调用，mogo 需要 claims。
        user_id = actor.user_id if isinstance(actor, ModelGatewayClaims) else str(actor or "")
        try:
            config = await get_model_config(model_instance_id, tenant_id)
        except ModelConfigError:
            # 配置解析失败时仍交给 get_llm_client_by_model_id 抛权威错误；
            # 这里只负责每轮预算与 reasoning 策略，不吞掉真正的配置错误。
            config = None
        message_id = ""
        if config is not None:
            if config.get("model_name"):
                request._input_budget = input_budget(config, request.maxTokens)
            config, message_id = await resolve_turn_config(
                config, tenant_id, user_id, request.sessionId, model_instance_id,
            )
        output_spec: dict[str, Any] = {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "model_instance_id": model_instance_id,
            "session_id": request.sessionId or "",
            "profile_version": request.profileVersion,
        }
        if getattr(request, "_project_id", ""):
            output_spec["project_id"] = request._project_id
        if message_id:
            output_spec["message_id"] = message_id
        # One gateway call = one llm_request_id; stream_guard's empty-stream retry reuses it
        # so the token_usage dispatcher settles it once instead of double-charging.
        output_spec["llm_request_id"] = id(request)

        def build(runtime_config: dict[str, Any]) -> BaseLLMClient:
            return build_llm_client_from_config(
                runtime_config,
                streaming=True,
                intent="chat",
                stage="dsh_agent_turn",
                output_spec=output_spec,
            )

        return await get_llm_client_by_model_id(
            model_instance_id,
            tenant_id=tenant_id,
            streaming=True,
            intent="chat",
            stage="dsh_agent_turn",
            output_spec=output_spec,
            config=config,
            builder=build,
        )

    @staticmethod
    def _validate_scope(request: ModelGatewayRequest, claims: ModelGatewayClaims) -> None:
        if request.profileVersion != claims.profile_version:
            raise ModelGatewayFailure("profile_scope_mismatch", "profile scope mismatch", retryable=False)
        if request.modelInstanceId != claims.model_instance_id:
            raise ModelGatewayFailure("model_scope_mismatch", "model scope mismatch", retryable=False)
        if request.provider != "askai-model-gateway":
            raise ModelGatewayFailure("provider_scope_mismatch", "provider scope mismatch", retryable=False)

    @staticmethod
    def _call_id(raw: dict[str, Any], block: dict[str, Any] | None = None) -> str:
        """Resolve the tool-call identity DSH correlates a tool result with.

        DSH puts the id on the message itself (``toolCallId``); older/other
        producers inline it in the content block. OpenAI-compatible providers
        reject a tool-role message without ``tool_call_id``, so both shapes are
        accepted instead of silently yielding an empty string.
        """
        sources = [raw, block or {}]
        for source in sources:
            for key in ("toolCallId", "tool_call_id", "tool_use_id", "callId", "call_id"):
                value = str(source.get(key) or "").strip()
                if value:
                    return value
        return ""

    @staticmethod
    def _lift_tool_call_ids(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Hoist block-level tool-call identities onto their tool message.

        ``normalize_tool_history`` correlates a tool result with its call using
        the id carried on the message. Some producers put that identity inside
        the ``tool-result`` block instead, so lift it before normalizing to
        keep the correlation intact.
        """
        lifted: list[dict[str, Any]] = []
        for raw in messages:
            if not isinstance(raw, dict) or str(raw.get("role") or "user") != "tool":
                lifted.append(raw)
                continue
            if ModelGatewayService._call_id(raw):
                lifted.append(raw)
                continue
            content = raw.get("content")
            blocks = [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []
            identifier = ""
            for block in blocks:
                if block.get("type") != "tool-result":
                    continue
                identifier = ModelGatewayService._call_id(block)
                if identifier:
                    break
            lifted.append({**raw, "toolCallId": identifier} if identifier else raw)
        return lifted

    @staticmethod
    def _tool_message_text(content: Any) -> str:
        """Collect the human-readable payload of a tool-role message."""
        if not isinstance(content, list):
            return str(content or "")
        parts: list[str] = []
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                parts.append(str(block.get("text") or ""))
            elif block.get("type") == "tool-result":
                parts.extend(
                    str(item.get("text") or "")
                    for item in list(block.get("content") or [])
                    if isinstance(item, dict) and item.get("type") == "text"
                )
        return "\n".join(part for part in parts if part)

    @staticmethod
    def _messages(request: ModelGatewayRequest) -> list[Message]:
        result: list[Message] = []
        if request.system:
            result.append(Message(role=Role.SYSTEM, content=request.system))
        history = normalize_tool_history(ModelGatewayService._lift_tool_call_ids(request.messages))
        tool_images: list[dict[str, Any]] = []
        for raw in history:
            role_value = str(raw.get("role") or "user")
            try:
                role = Role(role_value)
            except ValueError:
                role = Role.USER
            content = raw.get("content")
            if role is Role.TOOL:
                # DSH v4 sends a first-class tool message; older sessions put
                # the same call id inside a user-role tool-result block below.
                source = raw.get("source") if isinstance(raw.get("source"), dict) else {}
                call_id = ModelGatewayService._call_id(raw) or str(source.get("callId") or "")
                collect_tool_images(tool_images, call_id, content)
                if not call_id:
                    # OpenAI-compatible providers reject a tool-role message
                    # without tool_call_id. Log the raw shape instead of
                    # turning an unknown producer format into an opaque 400.
                    logger.warning(
                        "model_gateway_tool_message_without_call_id keys=%s",
                        sorted(str(key) for key in raw.keys()),
                    )
                result.append(Message(
                    role=Role.TOOL,
                    content=ModelGatewayService._tool_message_text(content),
                    tool_call_id=call_id or None,
                ))
                continue
            if isinstance(content, list):
                blocks = [block for block in content if isinstance(block, dict)]
                tool_results = [block for block in blocks if block.get("type") == "tool-result"]
                if tool_results:
                    for block in tool_results:
                        collect_tool_images(tool_images, ModelGatewayService._call_id(raw, block), block.get("content"))
                        result_text = "\n".join(
                            str(item.get("text") or "")
                            for item in list(block.get("content") or [])
                            if isinstance(item, dict) and item.get("type") == "text"
                        )
                        result.append(Message(
                            role=Role.TOOL,
                            content=result_text,
                            tool_call_id=ModelGatewayService._call_id(raw, block) or None,
                        ))
                    continue
                text = "\n".join(str(block.get("text") or "") for block in blocks if block.get("type") == "text")
                image_blocks = [block for block in blocks if block.get("type") == "image_url"]
                calls = [
                    {
                        "id": str(block.get("id") or ""),
                        "type": "function",
                        "function": {
                            "name": str(block.get("name") or ""),
                            "arguments": str(block.get("arguments") or "{}"),
                        },
                    }
                    for block in blocks if block.get("type") == "tool-call"
                ]
            else:
                text = str(content or "")
                calls = []
                image_blocks = []
            # Keep parallel tool replies contiguous before forwarding their images.
            if tool_images:
                result.append(Message(role=Role.USER, content=tool_images))
                tool_images = []
            message_content: Any = (
                [{"type": "text", "text": text}, *image_blocks]
                if image_blocks and role is Role.USER
                else text
            )
            result.append(Message(role=role, content=message_content, tool_calls=calls or None))
        if tool_images:
            result.append(Message(role=Role.USER, content=tool_images))
        return result

    @staticmethod
    def _usage(raw: dict[str, Any]) -> dict[str, int]:
        input_tokens = int(raw.get("inputTokens") or raw.get("prompt_tokens") or 0)
        output_tokens = int(raw.get("outputTokens") or raw.get("completion_tokens") or 0)
        result = {"inputTokens": input_tokens, "outputTokens": output_tokens}
        cache = int(raw.get("cacheReadTokens") or raw.get("cache_read_tokens") or 0)
        reasoning = int(raw.get("reasoningTokens") or raw.get("reasoning_tokens") or 0)
        if cache:
            result["cacheReadTokens"] = cache
        if reasoning:
            result["reasoningTokens"] = reasoning
        return result

    @staticmethod
    def _classify_provider_failure(exc: Exception) -> tuple[str, bool]:
        if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
            return "model_timeout", True
        if isinstance(exc, (httpx.RemoteProtocolError, httpx.ReadError)):
            return "model_transport", True
        text = str(exc).lower()
        if is_context_overflow(exc):
            return "context_window_exceeded", False
        if any(value in text for value in ("401", "403", "unauthorized", "api key", "authentication")):
            return "model_authentication_failed", False
        if any(value in text for value in ("insufficient quota", "balance", "credits exhausted")):
            return "model_quota_exhausted", False
        if any(value in text for value in ("429", "rate limit")):
            return "model_rate_limited", True
        if any(value in text for value in ("timeout", "timed out")):
            return "model_timeout", True
        return "model_provider_failed", True

    @staticmethod
    def _safe_message(exc: Exception) -> str:
        message = str(exc)[:2000]
        message = re.sub(r"\bsk-[A-Za-z0-9_-]{8,}\b", "[REDACTED]", message)
        message = re.sub(
            r"(?i)\b(api[_ -]?key|authorization|bearer)(\s*[:=]?\s*)[^\s,;]+",
            r"\1\2[REDACTED]",
            message,
        )
        return message or "model provider request failed"
