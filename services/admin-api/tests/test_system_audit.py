from datetime import datetime, timezone

from app.system_audit.middleware import _audit_result, _module_key
from app.system_audit.query import SystemAuditQuery


def test_module_key_uses_admin_route_namespace() -> None:
    assert _module_key("/api/models/model-1") == "models"
    assert _module_key("/api/position-roles/role-1") == "position-roles"
    assert _module_key("/api/settings/external-search") == "settings"


def test_management_item_exposes_safe_operation_metadata() -> None:
    item = SystemAuditQuery._management_item({
        "_id": "audit-1",
        "module_label": "模型中心",
        "action": "update",
        "actor": "admin@example.com",
        "target": "/api/models/model-1",
        "result": "success",
        "status_code": 200,
        "method": "PUT",
        "route": "/api/models/{model_id}",
        "duration_ms": 12,
        "client_ip": "127.0.0.1",
        "occurred_at": datetime(2026, 8, 23, 1, 2, tzinfo=timezone.utc),
        "body": {"apiKey": "must-not-leak"},
    })

    assert item["module"] == "模型中心"
    assert item["details"] == {
        "method": "PUT",
        "route": "/api/models/{model_id}",
        "durationMs": 12,
        "clientIp": "127.0.0.1",
    }
    assert "body" not in item["details"]


def test_permission_denial_is_a_failed_agent_activity() -> None:
    item = SystemAuditQuery._position_item({
        "_id": "audit-2",
        "action": "capability.denied",
        "actor": "employee-1",
        "target_id": "code_generation",
        "details": {"target": "code_generation"},
        "created_at": datetime(2026, 8, 23, 1, 2, tzinfo=timezone.utc),
    })
    assert item["category"] == "agent"
    assert item["result"] == "failed"
    assert item["target"] == "code_generation"


def test_audit_prefers_explicit_business_result_over_http_status() -> None:
    assert _audit_result(200, "failed") == "failed"
    assert _audit_result(200, "success") == "success"
    assert _audit_result(502, None) == "failed"


def test_occurred_at_serializes_panweidb_text_timestamps() -> None:
    # PanWeiDB reads timestamptz columns back as text, so the serializers must
    # accept text and still emit a Z-suffixed UTC timestamp instead of "".
    cases = {
        "2026-12-01T05:58:51.882874+00:00": "2026-12-01T05:58:51.882874Z",
        "2026-12-01 03:05:39.373187+00:00": "2026-12-01T03:05:39.373187Z",
        "2026-11-08 02:51:51.432000": "2026-11-08T02:51:51.432000Z",
    }
    for raw, expected in cases.items():
        assert SystemAuditQuery._management_item({"occurred_at": raw})["occurredAt"] == expected
        assert SystemAuditQuery._position_item({"created_at": raw})["occurredAt"] == expected
        assert SystemAuditQuery._tool_item({"occurred_at": raw})["occurredAt"] == expected
        assert SystemAuditQuery._legacy_directory_item({"created_at": raw})["occurredAt"] == expected


def test_occurred_at_keeps_datetime_and_missing_values() -> None:
    item = SystemAuditQuery._management_item({"occurred_at": datetime(2026, 8, 23, 1, 2, 15, tzinfo=timezone.utc)})
    assert item["occurredAt"] == "2026-08-23T01:02:15Z"
    assert SystemAuditQuery._management_item({})["occurredAt"] == ""
    assert SystemAuditQuery._management_item({"occurred_at": None})["occurredAt"] == ""
    assert SystemAuditQuery._management_item({"occurred_at": "not-a-time"})["occurredAt"] == ""
