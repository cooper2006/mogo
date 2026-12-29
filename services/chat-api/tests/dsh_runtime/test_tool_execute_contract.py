import pytest
from pydantic import ValidationError

from app.enterprise_capabilities.tools import ToolExecuteRequest


def _payload(**overrides):
    value = {
        "profileVersion": "profile-1",
        "sessionId": "session-1",
        "toolName": "knowledge_search",
        "actionId": "action-1",
        "idempotencyKey": "session-1:action-1",
        "arguments": {"query": "test"},
    }
    value.update(overrides)
    return value


def test_tool_execute_request_accepts_runtime_host_execution_permit():
    request = ToolExecuteRequest.model_validate(_payload(executionPermit=""))
    assert request.executionPermit == ""
    assert request.toolName == "knowledge_search"


def test_tool_execute_request_still_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        ToolExecuteRequest.model_validate(_payload(unexpectedField=True))
