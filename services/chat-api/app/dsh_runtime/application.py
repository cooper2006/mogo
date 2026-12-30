"""Process-local composition root for the DSH runtime boundary."""

from __future__ import annotations

import secrets
from typing import Any

from app.core.config import get_settings
from app.core.db import get_db
from app.dsh_runtime.bindings import KernelBindingRepository
from app.dsh_runtime.chat_service import DshChatService
from app.dsh_runtime.conversation import ConversationRepository
from app.dsh_runtime.events import KernelEventRepository
from app.dsh_runtime.events.turn_channel import TurnEventRegistry
from app.dsh_runtime.errors import DshRuntimeError
from app.dsh_runtime.gateway import DshAgentKernelGateway
from app.dsh_runtime.model_gateway.project_id import ProjectIdResolver
from app.dsh_runtime.model_gateway.service import ModelGatewayService
from app.dsh_runtime.model_gateway.token import ModelGatewayTokenService
from app.dsh_runtime.runtime_lock import RuntimeLock
from app.dsh_runtime.turn_backpressure import TurnBackpressure
from app.dsh_runtime.tool_gateway.token import ToolGatewayTokenService
from app.dsh_runtime.profile.catalog import MongoModelCatalog
from app.dsh_runtime.session_affinity import SessionAffinityCache
from app.dsh_runtime.profile.compiler import ModelProfileCompiler
from app.dsh_runtime.profile.tools import MongoToolCatalog, ToolProfileCompiler
from app.dsh_runtime.profile.skills import MongoSkillCatalog, SkillProfileCompiler
from app.dsh_runtime.profile.plugins import MongoPluginCatalog
from app.dsh_runtime.plugin_management.repository import PluginInstallationRepository
from app.dsh_runtime.profile.resolver import RuntimeProfileResolver
from app.dsh_runtime.profile.service import RuntimeProfilePublisher
from app.dsh_runtime.profile.store import MongoRuntimeProfileStore
from app.dsh_runtime.runtime_coordinator import RuntimeCoordinator
from app.dsh_runtime.desktop_bootstrap import DesktopRuntimeBootstrapService
from app.dsh_runtime.desktop_binding import DesktopCodeBindingService
from app.dsh_runtime.plugin_ui.service import PluginUiService
from app.dsh_runtime.directory_browser import DirectoryBrowserService
from app.dsh_runtime.transport import HttpKernelHostTransport, configured_runtime_hosts
from app.enterprise_capabilities.tools import EnterpriseToolRepository, EnterpriseToolService
from app.enterprise_capabilities.evidence import ExecutionEvidenceRepository
from app.enterprise_capabilities.delivery import AuthoritativeDeliveryRepository
from app.enterprise_capabilities.runtime import InternalCapabilityCatalog, InternalCapabilityService
from app.enterprise_capabilities.runtime.adapters import build_default_registry
from app.governance.position_policy import MongoEmployeePolicyResolver
from app.governance.topic_admission import TopicAdmissionService
from app.services.presentation.execution import PresentationJobRepository
from app.infrastructure.observability.config import log_print
from app.dsh_runtime.turn_recovery import TurnTerminalRecovery
from app.dsh_runtime.context_usage import ContextUsageReader


class DshRuntimeApplication:
    KERNEL_VERSION = "0.1.0-rc.6"

    def __init__(self) -> None:
        self._transport: HttpKernelHostTransport | None = None
        self.steering_gateway: DshAgentKernelGateway | None = None
        self.chat: DshChatService | None = None
        self.context_usage: ContextUsageReader | None = None
        self.tools: EnterpriseToolService | None = None
        self.model_gateway: ModelGatewayService | None = None
        self.desktop_bootstrap: DesktopRuntimeBootstrapService | None = None
        self.desktop_bindings: DesktopCodeBindingService | None = None
        self.directory_browser: DirectoryBrowserService | None = None
        # 重启扫描与 per-poll 会话收敛共用的 claim reconciler；在 start() 中接线。
        self.claim_recovery: TurnTerminalRecovery | None = None
        # 组织级话题准入闸门：服务端回合与桌面回合都必须在模型调用前经过它。
        self.topic_admission: TopicAdmissionService | None = None
        self.plugin_ui: PluginUiService | None = None
        self.host_healthy = False
        self.host_health_details: list[dict[str, Any]] = []

    async def start(self) -> None:
        settings = get_settings()
        db = get_db()
        secret = str(settings.DSH_MODEL_GATEWAY_SIGNING_SECRET or settings.ASKAI_ADMIN_JWT_SECRET or "")
        store = MongoRuntimeProfileStore()
        resolver = RuntimeProfileResolver(
            store,
            ModelGatewayTokenService(secret),
            gateway_url=settings.DSH_MODEL_GATEWAY_URL,
            tool_token_service=ToolGatewayTokenService(secret),
            tool_gateway_url=settings.DSH_TOOL_GATEWAY_URL,
            bundle_gateway_url=settings.DSH_TOOL_GATEWAY_URL.removesuffix("/tools") + "/skill-bundles",
            plugin_gateway_url=settings.DSH_TOOL_GATEWAY_URL.removesuffix("/tools") + "/plugin-archives",
        )
        self._transport = HttpKernelHostTransport(
            settings.DSH_RUNTIME_HOST_URL,
            base_urls=configured_runtime_hosts(settings.DSH_RUNTIME_HOSTS_URL),
            # Ownership probes (§12.4 option B) must reach individual replicas.
            # Behind a sticky LB the base URL is the LB alone, so the probe
            # would only ever ask whichever replica the LB picks.
            replica_urls=configured_runtime_hosts(settings.DSH_RUNTIME_REPLICA_URLS),
            timeout_seconds=settings.DSH_RUNTIME_HTTP_TIMEOUT_SECONDS,
            startup_timeout_seconds=300,
            access_token=settings.DSH_RUNTIME_HOST_TOKEN,
        )
        self.host_health_details = await self._probe_hosts()
        self.host_healthy = any(detail["healthy"] for detail in self.host_health_details)
        gateway = DshAgentKernelGateway(
            self._transport,
            kernel_version=self.KERNEL_VERSION,
            profile_resolver=resolver,
        )
        # 纯 Web 客户端没有本机 OS 目录对话框可用；目录浏览由宿主文件系统
        # 提供（DSH 的 browse 能力），chat-api 只做透传。
        self.directory_browser = DirectoryBrowserService(self._transport)
        # L3 backpressure: cap concurrent in-flight turns per chat-api
        # process so LLM load does not scale linearly with replica count.
        gateway.backpressure = TurnBackpressure(settings.DSH_RUNTIME_TURN_MAX_CONCURRENT)
        self.steering_gateway = gateway
        conversations = ConversationRepository(db)
        bindings = KernelBindingRepository(db)
        events = KernelEventRepository(db)
        turn_events = TurnEventRegistry(events)
        tool_repository = EnterpriseToolRepository()
        presentation_jobs = PresentationJobRepository()
        internal_catalog = InternalCapabilityCatalog()
        employee_policy = MongoEmployeePolicyResolver()
        internal_capabilities = InternalCapabilityService(build_default_registry())
        await store.ensure_indexes()
        await PluginInstallationRepository().ensure_indexes()
        await conversations.ensure_indexes()
        await bindings.ensure_indexes()
        await events.ensure_indexes()
        await tool_repository.ensure_indexes()
        await presentation_jobs.ensure_indexes()
        await presentation_jobs.recover_running()
        execution_evidence = ExecutionEvidenceRepository()
        authoritative_deliveries = AuthoritativeDeliveryRepository()
        await authoritative_deliveries.ensure_indexes()
        self.tools = EnterpriseToolService(
            tool_repository,
            store,
            internal_capabilities,
            turn_events=turn_events,
            execution_evidence=execution_evidence,
            authoritative_deliveries=authoritative_deliveries,
            employee_policy=employee_policy,
            presentation_jobs=presentation_jobs,
        )
        publisher = RuntimeProfilePublisher(
            ModelProfileCompiler(
                MongoModelCatalog(),
                ToolProfileCompiler(MongoToolCatalog(), internal_catalog, employee_policy),
                SkillProfileCompiler(MongoSkillCatalog(employee_policy)),
                plugin_catalog=MongoPluginCatalog(),
            ),
            store,
        )
        self.desktop_bootstrap = DesktopRuntimeBootstrapService(publisher, resolver)
        self.desktop_bindings = DesktopCodeBindingService(
            conversations, bindings, publisher, kernel_version=self.KERNEL_VERSION
        )
        # FR-006：模型网关按 sessionId 反查权威绑定得到 project_id。
        # 绑定行只在 desktop/Code 路径带 source_workspace_id；web 会话回退到
        # 会话自身的 chat_sessions.project_id（046 FR-004），否则用量行的项目
        # 维度会塌成 "default"。
        self.model_gateway = ModelGatewayService(
            project_resolver=ProjectIdResolver(
                bindings,
                conversations=conversations,
                redis_url=settings.DSH_KERNEL_REDIS_URL or None,
            )
        )
        self.topic_admission = TopicAdmissionService(db)
        coordinator = RuntimeCoordinator(
            gateway,
            bindings,
            SessionAffinityCache(
                settings.DSH_RUNTIME_REPLICA_URLS and settings.DSH_KERNEL_REDIS_URL or None,
                ttl_seconds=settings.DSH_SESSION_AFFINITY_CACHE_TTL_SECONDS,
            ),
            RuntimeLock(
                settings.DSH_KERNEL_REDIS_URL or None,
                ttl_seconds=settings.DSH_RUNTIME_LOCK_TTL_SECONDS,
            ) if settings.DSH_RUNTIME_DISTRIBUTED_LOCK else None,
        )
        self.context_usage = ContextUsageReader(bindings=bindings, coordinator=coordinator, gateway=gateway)
        self.plugin_ui = PluginUiService(
            publisher=publisher, coordinator=coordinator,
            runtime_host_url=settings.DSH_RUNTIME_HOST_URL,
            runtime_host_token=settings.DSH_RUNTIME_HOST_TOKEN,
            signing_secret=secret or settings.DSH_RUNTIME_HOST_TOKEN or secrets.token_urlsafe(48),
        )
        self.chat = DshChatService(
            gateway=gateway,
            coordinator=coordinator,
            conversations=conversations,
            bindings=bindings,
            events=events,
            profiles=publisher,
            kernel_version=self.KERNEL_VERSION,
            turn_events=turn_events,
            execution_evidence=execution_evidence,
            authoritative_deliveries=authoritative_deliveries,
            topic_admission=self.topic_admission,
        )
        # 重启后收敛孤儿 claim：与 session_live 的 per-poll 收敛共用同一 reconciler。
        # 扫描失败绝不阻断启动——剩余 claim 由后续 SSE 会话的 best-effort 收敛
        # 或下一次重启扫描重试（见 session_live._converge_before_first_poll）。
        self.claim_recovery = TurnTerminalRecovery(
            gateway=gateway,
            conversations=conversations,
            bindings=bindings,
            events=events,
            profiles=publisher,
            authoritative_deliveries=authoritative_deliveries,
        )
        try:
            finalized = await self.claim_recovery.reconcile_all_active_claims()
            if finalized:
                log_print(
                    f"[dsh_runtime.application] startup claim sweep finalized {finalized} claim(s)",
                    flush=True,
                )
        except Exception as exc:
            log_print(
                "[dsh_runtime.application] startup claim sweep suppressed "
                f"{type(exc).__name__}: {exc}",
                flush=True,
            )

    async def stop(self) -> None:
        if self.plugin_ui is not None:
            await self.plugin_ui.close()
        if self.chat is not None:
            await self.chat.shutdown()
        if self._transport is not None:
            await self._transport.close()
        self.steering_gateway = None
        self.chat = None
        self.context_usage = None
        self.tools = None
        self.model_gateway = None
        self.desktop_bootstrap = None
        self.desktop_bindings = None
        self.topic_admission = None
        self.plugin_ui = None
        self.claim_recovery = None
        self._transport = None
        self.host_healthy = False

    async def _probe_hosts(self) -> list[dict[str, Any]]:
        """Probe every configured Runtime Host replica concurrently.

        Returns one entry per replica (see ``HttpKernelHostTransport.probe_all_hosts``),
        so readiness can be derived from the aggregate instead of only the first host.
        """
        if self._transport is None:
            return []
        try:
            details = await self._transport.probe_all_hosts()
        except DshRuntimeError:
            details = []
        return details

    async def probe_host(self) -> bool:
        """Readiness is satisfied when **any** replica is healthy.

        With a single host this is behaviourally identical to the historical
        check. With multiple replicas it no longer reports a false "down" when the
        load balancer could still route around a failed node (and no longer reports
        a false "up" when only ``base_urls[0]`` happens to be alive).
        """
        if self._transport is None:
            self.host_healthy = False
            return False
        self.host_health_details = await self._probe_hosts()
        self.host_healthy = any(detail["healthy"] for detail in self.host_health_details)
        return self.host_healthy

    def require_plugin_ui(self) -> PluginUiService:
        if self.plugin_ui is None:
            raise RuntimeError("DSH Plugin UI is not started")
        return self.plugin_ui

    def require_transport(self) -> HttpKernelHostTransport:
        if self._transport is None:
            raise RuntimeError("DSH Runtime Application is not started")
        return self._transport

    def require_chat(self) -> DshChatService:
        if self.chat is None:
            raise RuntimeError("DSH Runtime Application is not started")
        return self.chat

    def require_tools(self) -> EnterpriseToolService:
        if self.tools is None:
            raise RuntimeError("DSH Tool Gateway is not started")
        return self.tools

    def require_desktop_bootstrap(self) -> DesktopRuntimeBootstrapService:
        if self.desktop_bootstrap is None:
            raise RuntimeError("DSH Desktop bootstrap service is not started")
        return self.desktop_bootstrap

    def require_desktop_bindings(self) -> DesktopCodeBindingService:
        if self.desktop_bindings is None:
            raise RuntimeError("DSH Desktop binding service is not started")
        return self.desktop_bindings

    def require_directory_browser(self) -> DirectoryBrowserService:
        if self.directory_browser is None:
            raise RuntimeError("DSH Runtime Application is not started")
        return self.directory_browser


dsh_runtime_application = DshRuntimeApplication()
