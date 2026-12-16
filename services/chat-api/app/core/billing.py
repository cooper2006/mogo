from __future__ import annotations
from app.core.tenant import DEFAULT_TENANT_ID

import logging
from datetime import datetime, timezone
from typing import Any, Dict

from app.core.db import get_db
from app.core.product_edition import member_limit

logger = logging.getLogger(__name__)

ORGANIZATION_COLLECTION = "organizations"
USER_COLLECTION = "end_users"

_ORG_TENANT_INDEX_READY = False


class ModelConfigError(ValueError):
    pass


class TenantIdRequiredError(ValueError):
    """058 T021：缺省租户 fail-closed。

    ``tenant_id`` 缺失/为缺省租户（``DEFAULT_TENANT_ID``）时不再短路放行。携带稳定的 ``code``
    （登记在 docs/error-codes.md §3），便于上层映射为 400 而不泄漏内部信息。
    不使用 ``QuotaExceededError``：后者签名只接受 layer/scope_id/kind，
    传 ``code=`` 会抛 TypeError，且语义上「入参缺失」≠「配额超限」。
    """

    code = "tenant_id_required"

    def __init__(self, message: str = "tenant_id is required") -> None:
        super().__init__(message)


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


async def ensure_organization_tenant_index() -> None:
    """幂等创建 organizations.tenant_id 唯一索引。

    建议在服务启动/迁移处显式调用；这里只做一次惰性兜底，避免每个请求都
    重复发 DDL。已存在等价索引或测试假 DB 不支持 create_index 时按告警跳过。
    """
    global _ORG_TENANT_INDEX_READY
    if _ORG_TENANT_INDEX_READY:
        return
    try:
        await get_db()[ORGANIZATION_COLLECTION].create_index(
            [("tenant_id", 1)], unique=True, name="organization_tenant_id_unique"
        )
    except Exception as exc:
        logger.warning(
            "organization tenant_id unique index unavailable",
            extra={"event": "db.index.reused_conflict", "error": str(exc)},
        )
    finally:
        _ORG_TENANT_INDEX_READY = True


async def get_or_create_organization(tenant_id: str, default_org_name: str = "个人空间", owner_id: str = "") -> Dict[str, Any]:
    """
    获取或自动兜底创建组织信息。
    """
    db = get_db()
    await ensure_organization_tenant_index()
    from app.product.extensions import get_product_extension

    defaults = dict(get_product_extension().organization_defaults)
    org = {
        "tenant_id": tenant_id,
        "org_name": default_org_name,
        "owner_user_id": str(owner_id),
        **defaults,
        "created_at": _now(),
        "updated_at": _now(),
    }
    # 唯一索引 + $setOnInsert upsert：并发首访只会落一条组织文档。
    await db[ORGANIZATION_COLLECTION].update_one(
        {"tenant_id": tenant_id}, {"$setOnInsert": org}, upsert=True
    )
    return await db[ORGANIZATION_COLLECTION].find_one({"tenant_id": tenant_id}) or org


async def settle_points_reservation(tenant_id: str, *, reserved: int, actual: int) -> None:
    """响应后修正请求前的原子预扣，按实际 tokens 结算。

    ``reserved<=0`` 时退化为原有的普通扣减；预扣路径只执行一次差额修正，
    重复回调（DLQ 重放）由调用方的 request_id upsert 去重。
    """
    if not str(tenant_id or "").strip() or str(tenant_id).strip() == DEFAULT_TENANT_ID:
        raise TenantIdRequiredError()
    reserved = max(int(reserved or 0), 0)
    if reserved == 0:
        await deduct_points_after_request(tenant_id, int(actual or 0))
        return
    db = get_db()
    org = await get_or_create_organization(tenant_id)
    if org.get("tier") == "free" or not org.get("is_own_model", False):
        delta = int(actual or 0) - reserved
        await db[ORGANIZATION_COLLECTION].update_one(
            {"tenant_id": tenant_id},
            {
                "$inc": {"used_points": delta, "reserved_points": -reserved},
                "$set": {"updated_at": _now()},
            },
        )


async def deduct_points_after_request(tenant_id: str, total_tokens: int) -> None:
    """
    当请求产生 Token 消费后，异步将其累计扣减。
    如果该组织是免费版（或者未开启 is_own_model），就计入系统账单；
    """
    # 058 T021 fail-closed：空/缺省/纯空白 tenant_id 一律拒绝，且必须在任何 DB
    # 访问之前生效（否则共享模型额度会被算到 "default" 或空白租户名下）。
    if not str(tenant_id or "").strip() or str(tenant_id).strip() == DEFAULT_TENANT_ID:
        raise TenantIdRequiredError()

    db = get_db()
    org = await get_or_create_organization(tenant_id)

    # 只有在使用系统默认模型，或者未启用自有模型时才累计额度点数消耗
    if org.get("tier") == "free" or not org.get("is_own_model", False):
        await db[ORGANIZATION_COLLECTION].update_one(
            {"tenant_id": tenant_id},
            {
                "$inc": {"used_points": total_tokens},
                "$set": {"updated_at": _now()}
            }
        )
        logger.info(
            "organization token points deducted",
            extra={"tenant_id": tenant_id, "tokens_deducted": total_tokens}
        )


async def check_member_limit(tenant_id: str) -> None:
    """
    添加成员时，前置校验当前组织的成员总数是否超限。
    """
    db = get_db()
    org = await get_or_create_organization(tenant_id)
    limit = member_limit(org)

    if limit is None:
        return

    # 统计 end_users 中本 tenant_id 的成员总数
    from app.api.endpoints.auth import USER_COLLECTION
    current_count = await db[USER_COLLECTION].count_documents({"tenant_id": tenant_id})

    if current_count >= limit:
        tier_label = "个人免费版"
        if org.get("tier") == "plus":
            tier_label = "个人 Plus 版"
        elif org.get("tier") == "pro":
            tier_label = "专业团队版"
        raise ValueError(
            f"当前组织属于 {tier_label}，最大成员数限制为 {limit} 人。已达上限，无法添加新成员。"
        )
