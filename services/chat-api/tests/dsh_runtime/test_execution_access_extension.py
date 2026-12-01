import asyncio
from types import SimpleNamespace

from app.product import execution_access
from app.dsh_runtime.profile.skills.execution_access import skill_execution_is_allowed
from app.api.endpoints import skills as skill_api
from app.services.skill_packages.execution_requirements import package_uses_execution


class Policy:
    # 产品扩展协议层：``policy.allows`` 的 ``main_id`` 形参由私有发行版注入对象
    # 决定，属于对外契约，**有意保留** main_id 命名。
    async def allows(self, *, main_id: str, user_id: str, capability: str) -> bool:
        return capability != "data.run_script@v1"


def test_community_has_no_execution_restriction(monkeypatch):
    monkeypatch.setattr(execution_access, "get_product_extension", lambda: SimpleNamespace(execution_access_policy=None))
    assert asyncio.run(execution_access.execution_is_allowed(
        main_id="tenant", user_id="member", capability="data.run_script@v1",
    ))


def test_package_can_declare_execution_without_bundled_scripts():
    assert package_uses_execution(files=(), tools=(), declared_requirement=True)


def test_workflow_script_requires_distribution_permission(monkeypatch):
    monkeypatch.setattr(execution_access, "get_product_extension", lambda: SimpleNamespace(execution_access_policy=Policy()))
    workflow = {"skill_contract": {"structure": {"workflow_nodes": [{"type": "script_plugin"}]}}}
    ordinary = {"skill_markdown": "Summarize a document"}
    package = {"skill_markdown": "Run the bundled script", "package_files": [{"path": "scripts/probe.sh"}]}
    installed_package = {"skill_markdown": "Run the bundled script", "package_requires_execution": True}
    assert not asyncio.run(skill_execution_is_allowed(row=workflow, tenant_id="tenant", user_id="member"))
    assert not asyncio.run(skill_execution_is_allowed(row=package, tenant_id="tenant", user_id="member"))
    assert not asyncio.run(skill_execution_is_allowed(row=installed_package, tenant_id="tenant", user_id="member"))
    assert asyncio.run(skill_execution_is_allowed(row=ordinary, tenant_id="tenant", user_id="member"))




