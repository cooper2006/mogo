"""Round 22 audit regression tests: bounded bulk-id payload fields."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.api.routes.directory import (
    MAX_DEPARTMENT_IDS,
    MAX_FIELD_OPTIONS,
    MAX_ROLE_IDS,
    OrgInviteCreatePayload,
    UserCreatePayload,
    UserFieldDefPayload,
    UserUpdatePayload,
)
from app.api.routes.position_roles import (
    MAX_CAPABILITY_KEYS,
    MAX_SKILL_IDS,
    MAX_TOOL_IDS,
    MAX_USER_IDS,
    BulkRoleAssignmentPayload,
    CapabilityOverridePayload,
    PositionRolePayload,
    UserRoleAssignmentPayload,
)


@pytest.mark.parametrize("field,cap", [
    ("toolIds", MAX_TOOL_IDS),
    ("skillIds", MAX_SKILL_IDS),
])
def test_position_role_payload_bulk_fields_bounded(field: str, cap: int) -> None:
    PositionRolePayload(name="r1", **{field: ["x"] * cap})
    with pytest.raises(ValidationError):
        PositionRolePayload(name="r1", **{field: ["x"] * (cap + 1)})


@pytest.mark.parametrize("field,cap", [
    ("roleIds", 200),
])
def test_user_role_assignment_bounded(field: str, cap: int) -> None:
    UserRoleAssignmentPayload(primaryRoleId="r1", **{field: ["r"] * cap})
    with pytest.raises(ValidationError):
        UserRoleAssignmentPayload(primaryRoleId="r1", **{field: ["r"] * (cap + 1)})


def test_bulk_role_assignment_bounded() -> None:
    BulkRoleAssignmentPayload(userIds=["u"] * MAX_USER_IDS, primaryRoleId="r1", roleIds=["r1"])
    with pytest.raises(ValidationError):
        BulkRoleAssignmentPayload(userIds=["u"] * (MAX_USER_IDS + 1), primaryRoleId="r1", roleIds=["r1"])
    with pytest.raises(ValidationError):
        BulkRoleAssignmentPayload(userIds=["u1"], primaryRoleId="r1", roleIds=["r"] * 201)


@pytest.mark.parametrize("field,cap", [
    ("allowCapabilities", MAX_CAPABILITY_KEYS),
    ("denyCapabilities", MAX_CAPABILITY_KEYS),
    ("allowToolIds", MAX_TOOL_IDS),
    ("denyToolIds", MAX_TOOL_IDS),
    ("allowSkillIds", MAX_SKILL_IDS),
    ("denySkillIds", MAX_SKILL_IDS),
])
def test_capability_override_bulk_fields_bounded(field: str, cap: int) -> None:
    CapabilityOverridePayload(**{field: ["x"] * cap}, reason="test")
    with pytest.raises(ValidationError):
        CapabilityOverridePayload(**{field: ["x"] * (cap + 1)}, reason="test")


def _user_create_base() -> dict:
    return {"name": "n", "mobile": "1", "email": "a@b.com", "primaryDepartmentId": "d1", "primaryRoleId": "r1"}


def test_user_payload_bulk_fields_bounded() -> None:
    UserCreatePayload(**_user_create_base(), roleIds=["r1"], departmentIds=["d"] * MAX_DEPARTMENT_IDS)
    with pytest.raises(ValidationError):
        UserCreatePayload(**_user_create_base(), roleIds=["r1"], departmentIds=["d"] * (MAX_DEPARTMENT_IDS + 1))
    with pytest.raises(ValidationError):
        UserCreatePayload(**_user_create_base(), roleIds=["r"] * 201)
    UserUpdatePayload(name="n", primaryDepartmentId="d1", departmentIds=["d"] * MAX_DEPARTMENT_IDS)
    with pytest.raises(ValidationError):
        UserUpdatePayload(name="n", primaryDepartmentId="d1", departmentIds=["d"] * (MAX_DEPARTMENT_IDS + 1))
    with pytest.raises(ValidationError):
        UserUpdatePayload(name="n", primaryDepartmentId="d1", roleIds=["r"] * 201)
    OrgInviteCreatePayload(primaryRoleId="r1", roleIds=["r"] * MAX_ROLE_IDS)
    with pytest.raises(ValidationError):
        OrgInviteCreatePayload(primaryRoleId="r1", roleIds=["r"] * (MAX_ROLE_IDS + 1))


def test_user_field_options_bounded() -> None:
    UserFieldDefPayload(fieldKey="k1", label="l", fieldType="select", options=["o"] * MAX_FIELD_OPTIONS)
    with pytest.raises(ValidationError):
        UserFieldDefPayload(fieldKey="k1", label="l", fieldType="select", options=["o"] * (MAX_FIELD_OPTIONS + 1))
