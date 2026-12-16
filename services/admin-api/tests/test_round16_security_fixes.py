from __future__ import annotations

import inspect
import urllib.error

import pytest

from app.api.routes import (
    directory,
    directory_scope,
    egress,
    invite_history,
    invite_members,
    memories,
    sandbox_executions,
    skills,
    topic_admission,
    tools,
    traffic_allocations,
)
from app.api.routes.platform import tenants
from app.api.routes import dsh_plugins, knowledge_documents
from app.core import http_limits
from app.services import skill_package_proxy

_PAGE_ROUTES = [
    (egress, "list_egress_logs"),
    (topic_admission, "read_rules"),
    (directory_scope, "scope_users"),
    (tenants, "list_tenants"),
    (sandbox_executions, "list_sandbox_executions"),
    (invite_members, "list_invite_members"),
    (invite_history, "list_org_invites"),
    (memories, "list_admin_memories"),
    (memories, "list_pending_approvals"),
    (directory, "list_audit_logs"),
    (traffic_allocations, "list_allocation_logs"),
]


def test_no_redirect_handler_refuses_redirects() -> None:
    with pytest.raises(urllib.error.URLError, match="refusing to follow redirect"):
        http_limits._NoRedirectHandler().redirect_request(
            None, None, 302, "Found", {}, "https://attacker.example/"
        )


def test_outbound_route_modules_do_not_use_default_redirecting_urlopen() -> None:
    for module in (
        skills, dsh_plugins, tools, knowledge_documents, skill_package_proxy, tenants,
    ):
        assert "urllib.request.urlopen(" not in inspect.getsource(module)


@pytest.mark.parametrize(("module", "endpoint_name"), _PAGE_ROUTES)
def test_admin_page_query_is_capped(module, endpoint_name: str) -> None:
    route = next(
        route for route in module.router.routes
        if getattr(getattr(route, "endpoint", None), "__name__", "") == endpoint_name
    )
    param = next(p for p in route.dependant.query_params if p.name == "page")
    assert any(getattr(m, "le", None) == 200 for m in param.field_info.metadata)
