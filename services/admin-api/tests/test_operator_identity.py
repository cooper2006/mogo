import asyncio

import pytest
from fastapi import HTTPException

from app.api.operations_access import get_system_operator


def test_host_operator_is_independent_of_group_and_tenant_protection():
    # mogo 契约（Round 46 / 同步规则 4）：租户 ``system_admin`` 账号组允许访问系统运维
    # 接口，不得收紧成只允许 platform_admin；但只有 is_system_operator 标记而缺少
    # is_protected 的半标记账号仍然拒绝。
    for admin in (
        {"is_system_operator": True},
        {"is_protected": True},
        {"group_code": "other"},
    ):
        with pytest.raises(HTTPException) as error:
            asyncio.run(get_system_operator(admin))
        assert error.value.status_code == 403
    for admin in (
        {"group_code": "system_admin"},
        {"is_system_operator": True, "is_protected": True, "group_code": "other"},
    ):
        assert asyncio.run(get_system_operator(admin)) == admin
