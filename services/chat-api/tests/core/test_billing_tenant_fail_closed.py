"""058 T022 — 缺省租户 fail-closed 回归。

T021 删除了 ``if tenant_id in ("default", ""): return`` 的短路放行分支，
本用例守住两个入口：缺少 tenant_id 时必须抛带稳定 code 的异常，且**不得**
触碰数据库（fail-closed 要在任何 I/O 之前生效）。
"""
from __future__ import annotations

import pytest

from app.core import billing


@pytest.mark.asyncio
@pytest.mark.parametrize("tenant_id", ["", "default"])
async def test_deduct_points_after_request_rejects_missing_tenant(tenant_id, monkeypatch):
    def _must_not_touch_db(*args, **kwargs):
        raise AssertionError("fail-closed 应在任何 DB 访问之前生效")

    monkeypatch.setattr(billing, "get_db", _must_not_touch_db)
    with pytest.raises(billing.TenantIdRequiredError) as exc:
        await billing.deduct_points_after_request(tenant_id, 100)
    assert exc.value.code == "tenant_id_required"


@pytest.mark.asyncio
@pytest.mark.parametrize("tenant_id", ["", "default", "   "])
async def test_settle_points_reservation_rejects_missing_tenant(tenant_id, monkeypatch):
    def _must_not_touch_db(*args, **kwargs):
        raise AssertionError("fail-closed 应在任何 DB 访问之前生效")

    monkeypatch.setattr(billing, "get_db", _must_not_touch_db)
    with pytest.raises(billing.TenantIdRequiredError) as exc:
        await billing.settle_points_reservation(tenant_id, reserved=80, actual=80)
    assert exc.value.code == "tenant_id_required"
