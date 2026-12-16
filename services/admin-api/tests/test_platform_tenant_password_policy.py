"""create_tenant must enforce the shared FR-1 password policy for both the
bootstrap admin and the optional employee account."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.api.routes.platform import tenants as platform_tenants

STRONG = "Str0ng!Passw0rd"
WEAK_ADMIN = "123456"
WEAK_EMPLOYEE = "abcdef"
PLATFORM_ADMIN = {"username": "root"}


def _payload(admin_password: str, employee_password: str | None = None) -> dict:
    payload = {
        "orgName": "Acme",
        "adminUsername": "admin@acme.example",
        "adminPassword": admin_password,
    }
    if employee_password is not None:
        payload["employee"] = {
            "username": "owner@acme.example",
            "password": employee_password,
            "name": "Owner",
        }
    return payload


@pytest.mark.asyncio
async def test_create_tenant_rejects_short_admin_password(monkeypatch) -> None:
    provision = AsyncMock(return_value={"tenant_id": "t1"})
    monkeypatch.setattr(platform_tenants, "provision_tenant", provision)

    with pytest.raises(HTTPException) as exc_info:
        await platform_tenants.create_tenant(_payload(WEAK_ADMIN), PLATFORM_ADMIN)

    assert exc_info.value.status_code == 400
    provision.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_tenant_rejects_weak_employee_password(monkeypatch) -> None:
    provision = AsyncMock(return_value={"tenant_id": "t1"})
    monkeypatch.setattr(platform_tenants, "provision_tenant", provision)

    with pytest.raises(HTTPException) as exc_info:
        await platform_tenants.create_tenant(
            _payload(STRONG, WEAK_EMPLOYEE), PLATFORM_ADMIN
        )

    assert exc_info.value.status_code == 400
    provision.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_tenant_accepts_strong_passwords(monkeypatch) -> None:
    provision = AsyncMock(return_value={"tenant_id": "t1"})
    monkeypatch.setattr(platform_tenants, "provision_tenant", provision)

    result = await platform_tenants.create_tenant(
        _payload(STRONG, STRONG), PLATFORM_ADMIN
    )

    assert result == {"tenant_id": "t1"}
    provision.assert_awaited_once()
    assert provision.await_args.kwargs["admin_password"] == STRONG
    assert provision.await_args.kwargs["employee_password"] == STRONG


@pytest.mark.asyncio
async def test_create_tenant_allows_omitted_employee_password(monkeypatch) -> None:
    provision = AsyncMock(return_value={"tenant_id": "t1"})
    monkeypatch.setattr(platform_tenants, "provision_tenant", provision)

    await platform_tenants.create_tenant(_payload(STRONG), PLATFORM_ADMIN)

    assert provision.await_args.kwargs["employee_password"] is None
