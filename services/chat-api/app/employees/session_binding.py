"""会话-员工绑定（051 FR-003 / FR-005）。

把「校验 → 物化档案 → 写回会话快照 → 审计」抽成单一实现，供两条生产路径
复用，避免两处各写一份校验（曾经只有 ``POST /sessions`` 一条，门户聊天流
声明的 ``output_spec.employee_id`` 无人消费——D1 断链）：

* ``POST /sessions`` 显式创建：**先校验后落库**，校验失败不留下孤儿会话（D2）；
* ``POST /chat`` 新建会话：客户端在 ``output_spec.employee_id`` 声明时，
  在 ``prepare_turn`` 创建会话后立即物化快照（D1）。

失败一律 fail-closed（404 不存在/不可见、409 未开通、422 引用失效）并落
001 审计汇；调用方只负责映射成 HTTP 响应。已存在会话不可重绑（051 口径：
档案在创建时一次性物化，之后以会话快照为权威）。
"""

from __future__ import annotations

from typing import Any

from app.core.tenant import add_tenant_scope

from .injection import merge_employee_into_session
from .model import EmployeeProfile
from .profile import EmployeeReferenceError, materialize_employee_profile
from .repository import EmployeeRepository


class EmployeeBindError(Exception):
    """员工绑定被拒（fail-closed）。``status_code`` 供 HTTP 层原样映射。"""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


async def resolve_bindable_employee(
    *,
    tenant_id: str,
    user_id: str,
    employee_id: str,
) -> EmployeeProfile:
    """校验员工可用性并物化档案快照；不可用抛 :class:`EmployeeBindError`。

    校验次序与 051 FR-005 一致：存在（含软删）→ 可见（创建者 ∪ 成员）→
    开通（status=active）→ 档案引用可物化。未知员工与不可见员工对外都是 404，
    不区分（避免枚举）。
    """

    repo = EmployeeRepository()
    row = await repo.get(tenant_id, employee_id)
    if not row:
        await repo.audit(tenant_id, user_id, "session.denied", employee_id, {"reason": "not_found"})
        raise EmployeeBindError(404, "员工不存在或不可用")
    if not repo._visible(row, user_id):
        await repo.audit(tenant_id, user_id, "session.denied", employee_id, {"reason": "not_visible"})
        raise EmployeeBindError(404, "员工不存在或不可用")
    if str(row.get("status") or "") != "active":
        await repo.audit(tenant_id, user_id, "session.denied", employee_id, {"reason": "not_active"})
        raise EmployeeBindError(409, "员工未开通或已停用")
    try:
        profile = await materialize_employee_profile(tenant_id, employee_id)
    except EmployeeReferenceError as exc:
        await repo.audit(
            tenant_id, user_id, "session.denied", employee_id,
            {"reason": "reference_invalid", "detail": str(exc)},
        )
        raise EmployeeBindError(422, f"员工档案引用失效：{exc}") from exc
    if profile is None:
        await repo.audit(tenant_id, user_id, "session.denied", employee_id, {"reason": "unavailable"})
        raise EmployeeBindError(404, "员工不存在或不可用")
    return profile


async def persist_employee_binding(
    *,
    session_id: Any,
    user_id: str,
    tenant_id: str,
    merged: dict[str, Any],
    db: Any | None = None,
) -> None:
    """把已合并的档案快照字段写回会话文档（创建后一次性写入）。

    ``db`` 缺省取 :class:`EmployeeRepository` 的库句柄（与 repository 共用同一
    数据访问入口，便于测试注入内存假库）。
    """

    target = db if db is not None else EmployeeRepository().db
    await target.chat_sessions.update_one(
        add_tenant_scope({"_id": session_id, "user_id": str(user_id)}, tenant_id),
        {"$set": {
            "employee_id": merged.get("employee_id"),
            "employee_profile": merged.get("employee_profile"),
            "employee_model_config": merged.get("employee_model_config"),
            "employee_memory_scope": merged.get("employee_memory_scope"),
            "knowledge_base_ids": merged.get("knowledge_base_ids"),
        }},
    )


async def bind_employee_to_session(
    *,
    session_doc: dict[str, Any],
    user_id: str,
    tenant_id: str,
    employee_id: str,
    profile: EmployeeProfile | None = None,
) -> dict[str, Any]:
    """物化员工快照并写回会话，返回合并后的会话文档。

    ``profile`` 可由调用方预先解析（D2 场景：先校验、再落库、最后写绑定），
    缺省时现场解析（失败抛 :class:`EmployeeBindError`）。
    """

    repo = EmployeeRepository()
    if profile is None:
        profile = await resolve_bindable_employee(
            tenant_id=tenant_id, user_id=user_id, employee_id=employee_id
        )
    merged = merge_employee_into_session(session_doc, profile)
    session_id = session_doc.get("_id", merged.get("_id"))
    await persist_employee_binding(
        session_id=session_id, user_id=user_id, tenant_id=tenant_id, merged=merged, db=repo.db
    )
    await repo.audit(
        tenant_id, user_id, "session.granted", employee_id, {"session_id": str(session_id)}
    )
    merged["_id"] = session_id
    return merged


def employee_turn_overrides(profile: EmployeeProfile) -> dict[str, Any]:
    """本轮生效的员工配置（知识库并集来源 / 模型优先来源 / agent 归因 id）。

    与已存在会话路径（``dsh_chat`` 读会话快照）同口径：知识库与调用方显式
    参数取并集，模型以员工配置优先，``agent_id`` 仅在无显式值时注入
    （051 FR-006 / 035 成本归因链路）。
    """

    model_config = dict(profile.model_config or {})
    return {
        "knowledge_base_ids": [
            str(item) for item in (profile.knowledge_base_ids or []) if str(item)
        ],
        "model_instance_id": str(model_config.get("model_instance_id") or ""),
        "agent_id": str(profile.employee_id or ""),
    }
