"""Regression: downstream lifecycle failures must not become opaque 500s.

The admin-api already answers personal-knowledge lifecycle calls with precise
status codes (404 not found, 409 document unavailable, 400 invalid file).
``KnowledgeLifecycleClient`` used to collapse every ``>=400`` into a plain
``RuntimeError``, and the endpoint's error mapper only knew ``LookupError``
(404) and ``PermissionError`` (403) — so a legitimate 409 surfaced in the
browser as ``500 Internal Server Error``.

Two behaviours are locked in here:
  1. the downstream status code and detail reach the caller intact;
  2. a resource whose upload never produced a document answers 409 with an
     actionable message instead of failing forever on retry.
"""
from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException

from app.api.endpoints import personal_knowledge
from app.services.personal_knowledge.errors import KnowledgeLifecycleError


# --- the error type itself ------------------------------------------------


def test_error_keeps_downstream_status_and_detail() -> None:
    err = KnowledgeLifecycleError(409, "knowledge_document_unavailable", action="relearn")
    assert err.status_code == 409
    assert err.code == "knowledge_document_unavailable"
    assert err.action == "relearn"


def test_error_parses_fastapi_json_detail_body() -> None:
    body = '{"detail":"knowledge_not_found"}'
    err = KnowledgeLifecycleError(404, body, action="relearn")
    assert err.code == "knowledge_not_found"


def test_error_parses_nested_code_field() -> None:
    body = '{"code":"DUPLICATE_FILENAME","message":"已存在同名文件"}'
    err = KnowledgeLifecycleError(409, body, action="upload")
    assert err.code == "DUPLICATE_FILENAME"


def test_error_message_is_human_readable() -> None:
    err = KnowledgeLifecycleError(409, "knowledge_document_unavailable")
    assert "重新上传" in err.message


def test_error_detail_is_a_plain_string() -> None:
    """The user-web client renders `detail` straight into a toast.

    60 call sites do `message.error(error?.response?.data?.detail || ...)`; an
    object would render as "[object Object]".
    """
    detail = KnowledgeLifecycleError(409, "knowledge_document_unavailable").as_detail()
    assert isinstance(detail, str)
    assert detail


# --- endpoint error mapping ----------------------------------------------


def test_lifecycle_error_maps_to_downstream_status() -> None:
    """The whole point: 409 stays 409, it does not become 500."""
    with pytest.raises(HTTPException) as excinfo:
        personal_knowledge._raise(
            KnowledgeLifecycleError(409, "knowledge_document_unavailable", action="relearn")
        )
    assert excinfo.value.status_code == 409
    assert "重新上传" in str(excinfo.value.detail)


def test_lifecycle_error_maps_404_to_404() -> None:
    with pytest.raises(HTTPException) as excinfo:
        personal_knowledge._raise(KnowledgeLifecycleError(404, "knowledge_not_found"))
    assert excinfo.value.status_code == 404


def test_lifecycle_error_maps_400_to_400() -> None:
    with pytest.raises(HTTPException) as excinfo:
        personal_knowledge._raise(KnowledgeLifecycleError(400, "文件内容与扩展名不匹配"))
    assert excinfo.value.status_code == 400


def test_lookup_error_still_maps_to_404() -> None:
    with pytest.raises(HTTPException) as excinfo:
        personal_knowledge._raise(LookupError("knowledge_missing"))
    assert excinfo.value.status_code == 404


def test_permission_error_still_maps_to_403() -> None:
    with pytest.raises(HTTPException) as excinfo:
        personal_knowledge._raise(PermissionError("knowledge_owner_required"))
    assert excinfo.value.status_code == 403


# --- relearn on a resource that never produced a document ------------------


class _FakeAccess:
    def __init__(self, resource: dict) -> None:
        self.resource = resource
        self.is_owner = True


class _FakeAccessService:
    def __init__(self, resource: dict) -> None:
        self._resource = resource

    async def require_owner(self, *, tenant_id: str, user_id: str, resource_id: str) -> _FakeAccess:
        return _FakeAccess(self._resource)


class _FakePrincipal:
    tenant_id = "tenant"
    user_id = "user"


def _run_relearn(monkeypatch: pytest.MonkeyPatch, resource: dict) -> dict:
    """Invoke the endpoint with a stubbed access service and no downstream call."""
    monkeypatch.setattr(
        personal_knowledge.service, "access", _FakeAccessService(resource), raising=False
    )

    called: dict = {}

    async def _never_called(**kwargs):  # pragma: no cover - must not run
        called["hit"] = True
        raise AssertionError("downstream must not be called for a document-less resource")

    monkeypatch.setattr(personal_knowledge, "knowledge_lifecycle_client", _FakeClient(_never_called))
    return asyncio.run(personal_knowledge.relearn("res-1", _FakePrincipal()))


class _FakeClient:
    def __init__(self, action_impl) -> None:
        self._action_impl = action_impl

    async def action(self, **kwargs):
        return await self._action_impl(**kwargs)


def test_relearn_without_any_document_returns_409(monkeypatch: pytest.MonkeyPatch) -> None:
    """A resource whose upload was rejected has nothing to re-parse."""
    resource = {
        "_id": "res-1",
        "status": "failed",
        "active_document_id": "",
        "processing_document_id": "",
    }
    with pytest.raises(HTTPException) as excinfo:
        _run_relearn(monkeypatch, resource)
    assert excinfo.value.status_code == 409
    assert "重新上传" in str(excinfo.value.detail)


def test_relearn_with_active_document_proceeds(monkeypatch: pytest.MonkeyPatch) -> None:
    """The normal path must still reach the downstream client."""
    resource = {
        "_id": "res-1",
        "status": "indexed",
        "active_document_id": "doc-1",
        "processing_document_id": "",
    }
    reached: dict = {}

    async def _ok(**kwargs):
        reached["hit"] = True
        return {"id": "doc-1", "status": "pending_parse"}

    monkeypatch.setattr(personal_knowledge.service, "access", _FakeAccessService(resource), raising=False)
    monkeypatch.setattr(personal_knowledge, "knowledge_lifecycle_client", _FakeClient(_ok))

    class _FakeCollection:
        async def update_one(self, *args, **kwargs):
            return None

    class _FakeResult:
        knowledge_resources = _FakeCollection()

    monkeypatch.setattr(personal_knowledge, "get_db", lambda: _FakeResult())

    result = asyncio.run(personal_knowledge.relearn("res-1", _FakePrincipal()))
    assert reached.get("hit") is True
    assert result["code"] == 0
