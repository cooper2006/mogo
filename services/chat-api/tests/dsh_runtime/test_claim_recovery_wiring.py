"""回归：重启后的 claim sweep 必须在 application.start() 中真正接线。

审计 finding：turn_recovery.reconcile_all_active_claims 全仓库无调用；
session_live 通过 getattr(application, "claim_recovery", None) 取 reconciler，
但 application 从未赋值，导致重启后孤儿 claim 无启动扫描、per-poll 收敛也是死的。
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import app.dsh_runtime.application as application_module
from app.dsh_runtime.application import DshRuntimeApplication


def _settings() -> SimpleNamespace:
    return SimpleNamespace(
        DSH_MODEL_GATEWAY_SIGNING_SECRET="test-secret",
        ASKAI_ADMIN_JWT_SECRET="",
        DSH_MODEL_GATEWAY_URL="http://gateway",
        DSH_TOOL_GATEWAY_URL="http://tool-gateway/tools",
        DSH_RUNTIME_HOST_URL="http://runtime-host",
        DSH_RUNTIME_HOSTS_URL="",
        DSH_RUNTIME_REPLICA_URLS="",
        DSH_RUNTIME_HTTP_TIMEOUT_SECONDS=5,
        DSH_RUNTIME_HOST_TOKEN="token",
        DSH_KERNEL_REDIS_URL="",
        DSH_RUNTIME_LOCK_TTL_SECONDS=60,
        DSH_RUNTIME_DISTRIBUTED_LOCK=False,
        DSH_RUNTIME_TURN_MAX_CONCURRENT=8,
        DSH_SESSION_AFFINITY_CACHE_TTL_SECONDS=60,
    )


def _async_class() -> MagicMock:
    """类桩：其实例上的异步方法可直接 await。"""
    stub = MagicMock()
    stub.return_value = AsyncMock()
    return stub


_START_DEPS = (
    "get_db",
    "MongoRuntimeProfileStore",
    "RuntimeProfileResolver",
    "ModelGatewayTokenService",
    "ToolGatewayTokenService",
    "HttpKernelHostTransport",
    "DshAgentKernelGateway",
    "DirectoryBrowserService",
    "TurnBackpressure",
    "ConversationRepository",
    "KernelBindingRepository",
    "KernelEventRepository",
    "TurnEventRegistry",
    "EnterpriseToolRepository",
    "PresentationJobRepository",
    "InternalCapabilityCatalog",
    "MongoEmployeePolicyResolver",
    "InternalCapabilityService",
    "build_default_registry",
    "PluginInstallationRepository",
    "RuntimeProfilePublisher",
    "ModelProfileCompiler",
    "MongoModelCatalog",
    "ToolProfileCompiler",
    "MongoToolCatalog",
    "SkillProfileCompiler",
    "MongoSkillCatalog",
    "MongoPluginCatalog",
    "DesktopRuntimeBootstrapService",
    "DesktopCodeBindingService",
    "ModelGatewayService",
    "ProjectIdResolver",
    "TopicAdmissionService",
    "RuntimeCoordinator",
    "SessionAffinityCache",
    "RuntimeLock",
    "PluginUiService",
    "EnterpriseToolService",
    "ExecutionEvidenceRepository",
    "AuthoritativeDeliveryRepository",
    "DshChatService",
)


def _start_app(reconciler_cls: type) -> DshRuntimeApplication:
    patches = {name: _async_class() for name in _START_DEPS}
    patches["get_settings"] = MagicMock(return_value=_settings())
    patches["configured_runtime_hosts"] = MagicMock(return_value=[])
    patches["TurnTerminalRecovery"] = reconciler_cls
    with patch.multiple(application_module, **patches), patch.object(
        DshRuntimeApplication,
        "_probe_hosts",
        new=AsyncMock(return_value=[{"healthy": True}]),
    ):
        app = DshRuntimeApplication()
        asyncio.run(app.start())
    return app


class _FakeReconciler:
    instances: list["_FakeReconciler"] = []

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        self.sweep_calls = 0
        self.fail = False
        _FakeReconciler.instances.append(self)

    async def reconcile_all_active_claims(self) -> int:
        self.sweep_calls += 1
        if self.fail:
            raise RuntimeError("sweep exploded")
        return 1


def test_start_wires_claim_recovery_and_runs_one_initial_sweep() -> None:
    _FakeReconciler.instances = []
    app = _start_app(_FakeReconciler)
    reconciler = _FakeReconciler.instances[-1]
    assert app.claim_recovery is reconciler
    assert reconciler.sweep_calls == 1
    assert set(reconciler.kwargs) == {
        "gateway",
        "conversations",
        "bindings",
        "events",
        "profiles",
        "authoritative_deliveries",
    }


def test_start_sweep_failure_does_not_block_startup() -> None:
    class _FailingReconciler(_FakeReconciler):
        def __init__(self, **kwargs) -> None:
            super().__init__(**kwargs)
            self.fail = True

    _FakeReconciler.instances = []
    app = _start_app(_FailingReconciler)
    assert isinstance(app.claim_recovery, _FailingReconciler)
    assert app.claim_recovery.sweep_calls == 1
    assert app.chat is not None


def test_session_live_reads_the_wired_reconciler() -> None:
    from app.dsh_runtime import session_live

    recovery = MagicMock()
    with patch.object(
        application_module,
        "dsh_runtime_application",
        SimpleNamespace(claim_recovery=recovery),
    ):
        assert (
            session_live._process_claim_reconciler()
            is recovery.reconcile_session_claims
        )
    with patch.object(
        application_module,
        "dsh_runtime_application",
        SimpleNamespace(),
    ):
        assert session_live._process_claim_reconciler() is None
