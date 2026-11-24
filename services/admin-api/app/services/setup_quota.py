from __future__ import annotations

from app.core.db import get_db
from app.core.quota_policy import (
    ORG_QUOTA_POLICY_COLLECTION,
    USER_QUOTA_LOG_COLLECTION,
    USER_QUOTA_POLICY_COLLECTION,
    normalize_period,
    normalize_timezone,
    utc_now,
)


async def configure_setup_quotas(
    *,
    tenant_id: str,
    total_tokens: int,
    default_user_tokens: int,
    period: str,
    timezone_name: str,
    operator: str,
) -> None:
    """T036: configure a tenant's quota policy during setup.

    Both ``total_tokens`` and ``default_user_tokens`` may be ``0`` — that is
    the "unlimited" form (decision 12). The only constraint that remains:
    when both are non-zero, the per-user default must not exceed the org
    total.
    """
    # JS 安全整数上限：超过后前端/JSON 精度丢失，前后端统一拒绝。
    # 0 表示不限额（decision 12），因此合法区间为 0..MAX_SAFE_TOKEN_QUOTA。
    max_safe_quota = 9007199254740991
    for label, value in (("企业总 Token", total_tokens), ("员工默认 Token", default_user_tokens)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label}必须是整数")
        if value < 0:
            raise ValueError(f"{label}不能为负数")
        if value > max_safe_quota:
            raise ValueError(f"{label}不能超过 {max_safe_quota}（超过后数值精度无法保证）")
    if total_tokens > 0 and default_user_tokens > 0 and default_user_tokens > total_tokens:
        raise ValueError("员工默认 Token 不能超过企业总 Token")

    unlimited = total_tokens == 0
    db = get_db()
    now = utc_now()
    normalized_period = normalize_period(period)
    normalized_timezone = normalize_timezone(timezone_name)
    await db[ORG_QUOTA_POLICY_COLLECTION].update_one(
        {"tenant_id": tenant_id},
        {
            "$set": {
                "total_tokens": int(total_tokens),
                "unlimited": unlimited,
                "period": normalized_period,
                "timezone": normalized_timezone,
                "status": "active",
                "updated_by": operator,
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )
    await db[USER_QUOTA_POLICY_COLLECTION].update_one(
        {"tenant_id": tenant_id, "scope_type": "all", "scope_id": ""},
        {
            "$set": {
                "quota_tokens": int(default_user_tokens),
                "period": normalized_period,
                "priority": 10,
                "status": "active",
                "updated_by": operator,
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )
    await db[USER_QUOTA_LOG_COLLECTION].insert_many(
        [
            {
                "tenant_id": tenant_id,
                "user_id": "org_policy",
                "action": "setup_org",
                "before_quota_tokens": 0,
                "after_quota_tokens": int(total_tokens),
                "delta_tokens": int(total_tokens),
                "reason": "初始化企业总额度",
                "operator": operator,
                "created_at": now,
            },
            {
                "tenant_id": tenant_id,
                "user_id": "default_policy",
                "action": "setup_default",
                "before_quota_tokens": 0,
                "after_quota_tokens": int(default_user_tokens),
                "delta_tokens": int(default_user_tokens),
                "reason": "初始化员工默认额度",
                "operator": operator,
                "created_at": now,
            },
        ]
    )
