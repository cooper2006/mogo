from __future__ import annotations

import asyncio

import pytest

from app.services.personal_knowledge import document_selection as selection


class FindCursor:
    def __init__(self, rows, collection):
        self.rows = rows
        self.collection = collection
        self.sort_spec = None

    def sort(self, spec):
        self.sort_spec = spec
        return self

    async def to_list(self, *, length):
        assert length is None
        return self.rows[:length] if length is not None else self.rows


class Collection:
    def __init__(self, rows):
        self.rows = rows
        self.find_query = None
        self.sort_spec = None

    def find(self, query):
        self.find_query = query
        cursor = FindCursor(self.rows, self)
        self.last_cursor = cursor
        return cursor


class Db:
    def __init__(self, grants, resources):
        self.resource_grants = Collection(grants)
        self.knowledge_resources = Collection(resources)

    def __getitem__(self, name):
        return getattr(self, name)


def test_shared_selection_pages_without_a_grant_count_cap(monkeypatch):
    resource = {
        "_id": "document-1001", "tenant_id": "tenant", "owner_user_id": "owner",
        "name": "审核规则", "status": "indexed", "active_document_id": "parsed-1001",
        "deleted_at": None,
    }
    extra = [
        {"_id": f"document-{i}", "tenant_id": "tenant", "name": f"item-{i}",
         "status": "indexed", "active_document_id": f"parsed-{i}", "deleted_at": None}
        for i in range(2, 1502)
    ]
    db = Db(
        [{"resource_id": "document-1001", "status": "active"}],
        [resource, *extra],
    )
    monkeypatch.setattr(selection, "get_db", lambda: db)

    async def attach_people(self, tenant_id, items):
        assert tenant_id == "tenant"

    monkeypatch.setattr(selection.PersonalKnowledgeService, "_attach_people", attach_people)
    result = asyncio.run(selection.search_selectable_documents(
        tenant_id="tenant", user_id="recipient", view="shared", directory_id="all",
        keyword="合同.*", page=51, page_size=20,
    ))

    assert result["total"] == 1501
    assert len(result["items"]) == 20
    assert db.resource_grants.find_query["recipient_user_id"] == "recipient"
    assert db.resource_grants.find_query["tenant_id"] == "tenant"
    assert db.knowledge_resources.find_query["_id"]["$in"] == ["document-1001"]
    keyword_match = db.knowledge_resources.find_query["$or"]
    assert keyword_match[0]["name"]["$regex"] == r"合同\.\*"
    assert db.knowledge_resources.last_cursor.sort_spec == [("updated_at", -1), ("_id", -1)]


def test_shared_selection_projects_grant_and_returns_empty_without_grants(monkeypatch):
    resource = {
        "_id": "document-2001", "tenant_id": "tenant", "owner_user_id": "owner",
        "name": "审核规则", "status": "indexed", "active_document_id": "parsed-2001",
        "deleted_at": None,
    }
    db = Db([{"resource_id": "document-2001", "status": "active"}], [resource])
    monkeypatch.setattr(selection, "get_db", lambda: db)

    async def attach_people(self, tenant_id, items):
        assert tenant_id == "tenant"

    monkeypatch.setattr(selection.PersonalKnowledgeService, "_attach_people", attach_people)
    result = asyncio.run(selection.search_selectable_documents(
        tenant_id="tenant", user_id="recipient", view="shared", directory_id="all",
        keyword="", page=1, page_size=20,
    ))
    assert result["total"] == 1
    assert result["items"][0]["id"] == "document-2001"
    assert result["items"][0]["activeDocumentId"] == "parsed-2001"
    assert result["items"][0]["accessStatus"] == "active"

    db.resource_grants.rows = []
    empty = asyncio.run(selection.search_selectable_documents(
        tenant_id="tenant", user_id="recipient", view="shared", directory_id="all",
        keyword="", page=1, page_size=20,
    ))
    assert empty == {"items": [], "total": 0, "page": 1, "pageSize": 20}


def test_selection_rejects_unparsed_document(monkeypatch):
    class Access:
        resource = {"status": "pending_parse", "active_document_id": "", "deleted_at": None}
        grant = None

    async def require_view(self, **kwargs):
        return Access()

    monkeypatch.setattr(selection.PersonalKnowledgeAccessService, "require_view", require_view)
    with pytest.raises(LookupError, match="knowledge_document_not_ready"):
        asyncio.run(selection.selectable_document(
            tenant_id="tenant", user_id="user", resource_id="document",
        ))


def test_workflow_binding_requires_current_document_access(monkeypatch):
    checked = []

    async def selectable_document(**kwargs):
        checked.append(kwargs)
        raise PermissionError("knowledge_forbidden")

    monkeypatch.setattr(selection, "selectable_document", selectable_document)
    node = {"type": "read_material", "businessConfig": {
        "sourceType": "knowledge_document", "knowledgeScope": "personal",
        "knowledgeSourceId": "revoked-document",
    }}
    with pytest.raises(PermissionError, match="knowledge_forbidden"):
        asyncio.run(selection.validate_personal_workflow_documents(
            tenant_id="tenant", user_id="editor", nodes=[node],
        ))
    assert checked == [{
        "tenant_id": "tenant", "user_id": "editor", "resource_id": "revoked-document",
    }]
