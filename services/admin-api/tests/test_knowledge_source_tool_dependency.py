import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from app.api.routes.tools import delete_tool


def test_delete_rejects_tool_used_by_external_knowledge():
    bindings = SimpleNamespace(find_one=AsyncMock(return_value={"_id": "binding"}))
    tools = SimpleNamespace(delete_one=AsyncMock())
    class FakeDatabase:
        external_tools = tools

        def __getitem__(self, key):
            assert key == "knowledge_retrieval_sources"
            return bindings

    db = FakeDatabase()

    with patch("app.api.routes.tools.get_db", return_value=db):
        with pytest.raises(HTTPException) as error:
            asyncio.run(delete_tool("tool-1", {"tenant_id": "org-1"}))

    assert error.value.status_code == 409
    tools.delete_one.assert_not_awaited()
    bindings.find_one.assert_awaited_once_with(
        {"tenant_id": "org-1", "config.mode": "external", "config.toolId": "tool-1"},
        {"_id": 1},
    )


def test_delete_removes_connector_install_records():
    """Deleting a tool also drops its connector install record so the template stops showing as installed."""
    bindings = SimpleNamespace(find_one=AsyncMock(return_value=None))
    tools = SimpleNamespace(delete_one=AsyncMock(return_value=SimpleNamespace(deleted_count=1)))
    installs = SimpleNamespace(delete_many=AsyncMock(return_value=SimpleNamespace(deleted_count=1)))

    class FakeDatabase:
        external_tools = tools

        def __getitem__(self, key):
            if key == "knowledge_retrieval_sources":
                return bindings
            assert key == "connector_installs"
            return installs

    with patch("app.api.routes.tools.get_db", return_value=FakeDatabase()):
        result = asyncio.run(delete_tool("tool-1", {"tenant_id": "org-1"}))

    assert result == {"id": "tool-1"}
    installs.delete_many.assert_awaited_once_with({"tenant_id": "org-1", "tool_id": "tool-1"})


def test_delete_keeps_install_records_when_tool_missing():
    """A missing tool short-circuits with 404 and must not touch install records."""
    bindings = SimpleNamespace(find_one=AsyncMock(return_value=None))
    tools = SimpleNamespace(delete_one=AsyncMock(return_value=SimpleNamespace(deleted_count=0)))
    installs = SimpleNamespace(delete_many=AsyncMock())

    class FakeDatabase:
        external_tools = tools

        def __getitem__(self, key):
            if key == "knowledge_retrieval_sources":
                return bindings
            return installs

    with patch("app.api.routes.tools.get_db", return_value=FakeDatabase()):
        with pytest.raises(HTTPException) as error:
            asyncio.run(delete_tool("tool-1", {"tenant_id": "org-1"}))

    assert error.value.status_code == 404
    installs.delete_many.assert_not_awaited()
