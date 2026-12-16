from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.api.endpoints.models import _scoped_tenant
from app.api.principal import ApiPrincipal, resolve_request_tenant


def _request(query: bytes = b"") -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "query_string": query, "headers": []})


def test_request_tenant_uses_principal_for_end_user() -> None:
    principal = ApiPrincipal(kind="end_user", tenant_id="tenant-b", user_id="u1")
    assert asyncio.run(resolve_request_tenant(_request(), principal)) == "tenant-b"
    assert asyncio.run(resolve_request_tenant(_request(b"tenantId=tenant-b"), principal)) == "tenant-b"


def test_request_tenant_for_admin_service_reads_query() -> None:
    admin = ApiPrincipal(kind="admin_service", tenant_id="default")
    assert asyncio.run(resolve_request_tenant(_request(b"tenantId=tenant-c"), admin)) == "tenant-c"
    assert asyncio.run(resolve_request_tenant(_request(), admin)) == "default"


def test_scoped_tenant_ignores_requested_tenant_for_end_user() -> None:
    end_user = ApiPrincipal(kind="end_user", tenant_id="tenant-b", user_id="u1")
    assert _scoped_tenant("default", end_user) == "tenant-b"
    assert _scoped_tenant("", end_user) == "tenant-b"
    admin = ApiPrincipal(kind="admin_service", tenant_id="default")
    assert _scoped_tenant("tenant-c", admin) == "tenant-c"
