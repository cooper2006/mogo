from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager

from app.knowledge.retrieval import retrieval_client as module


def test_cross_knowledge_base_merge_uses_relevance_not_match_type(monkeypatch):
    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            pass

        def json(self):
            return self.data

        async def aiter_bytes(self):
            yield json.dumps(self.data).encode()

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        @asynccontextmanager
        async def stream(self, _method, _url, *, json, **_kwargs):
            if json["knowledgeBaseId"] == "first":
                yield Response({"items": [{"documentId": "semantic", "chunkId": "a", "score": 9.0}]})
            else:
                yield Response({"items": [{"documentId": "exact", "chunkId": "b", "score": 1.0,
                                           "matchType": "exact_identifier"}]})

    monkeypatch.setattr(module.httpx, "AsyncClient", lambda **_: Client())
    client = object.__new__(module.KnowledgeRetrievalClient)
    client.base_url = "http://test"
    client.service_token = "token"
    client.timeout = 1
    result = asyncio.run(client.search(query="PX2024001", tenant_id="tenant", knowledge_base_ids=["first", "second"], top_n=1))
    assert [item.chunkId for item in result.items] == ["a"]


def test_retrieval_mode_is_controlled_by_processing_service_config(monkeypatch):
    seen = []

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"retrievalMode": "hybrid", "items": []}

        async def aiter_bytes(self):
            yield b'{"retrievalMode": "hybrid", "items": []}'

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        @asynccontextmanager
        async def stream(self, _method, _url, *, json, **_kwargs):
            seen.append(json)
            yield Response()

    monkeypatch.setattr(module.httpx, "AsyncClient", lambda **_: Client())
    client = object.__new__(module.KnowledgeRetrievalClient)
    client.base_url = "http://test"
    client.service_token = "token"
    client.timeout = 1
    result = asyncio.run(client.search(query="考勤职责", tenant_id="tenant", knowledge_base_ids=["kb"]))
    assert seen[0]["retrievalMode"] is None
    assert result.retrievalMode == "hybrid"


def _client_with_recorded_requests(monkeypatch, responses_by_kb):
    seen = []

    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            pass

        def json(self):
            return self.data

        async def aiter_bytes(self):
            yield json.dumps(self.data).encode()

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        @asynccontextmanager
        async def stream(self, _method, _url, *, json, **_kwargs):
            seen.append(json)
            key = (json["knowledgeBaseId"], tuple(json.get("filters", {}).get("documentIds", [])))
            yield Response(responses_by_kb.get(key, {"items": []}))

    monkeypatch.setattr(module.httpx, "AsyncClient", lambda **_: Client())
    client = object.__new__(module.KnowledgeRetrievalClient)
    client.base_url = "http://test"
    client.service_token = "token"
    client.timeout = 1
    return client, seen


def test_document_scope_only_queries_selected_organization_documents(monkeypatch):
    client, seen = _client_with_recorded_requests(monkeypatch, {
        ("", ("doc-org",)): {"items": [{"documentId": "doc-org", "chunkId": "c1", "score": 0.9}]},
    })
    result = asyncio.run(client.search(
        query="组织制度", tenant_id="tenant", knowledge_base_ids=[], document_ids=["doc-org"], top_n=5,
    ))
    assert [(item["knowledgeBaseId"], item["filters"]) for item in seen] == [("", {"documentIds": ["doc-org"]})]
    assert [item.chunkId for item in result.items] == ["c1"]


def test_knowledge_base_and_document_scope_union_dedupes_chunks(monkeypatch):
    client, seen = _client_with_recorded_requests(monkeypatch, {
        ("kb-mine", ()): {"items": [{"documentId": "doc-a", "chunkId": "same", "score": 0.7}, {"documentId": "doc-a", "chunkId": "mine", "score": 0.8}]},
        ("", ("doc-org",)): {"items": [{"documentId": "doc-a", "chunkId": "same", "score": 0.95}, {"documentId": "doc-org", "chunkId": "org", "score": 0.6}]},
    })
    result = asyncio.run(client.search(
        query="制度", tenant_id="tenant", knowledge_base_ids=["kb-mine"], document_ids=["doc-org"], top_n=5,
    ))
    assert [(item["knowledgeBaseId"], item["filters"]) for item in seen] == [
        ("kb-mine", {}),
        ("", {"documentIds": ["doc-org"]}),
    ]
    assert [(item.documentId, item.chunkId) for item in result.items] == [
        ("doc-a", "mine"), ("doc-a", "same"), ("doc-org", "org"),
    ]
    assert result.total == 3


def test_kernel_turn_context_keeps_selected_knowledge_documents():
    from app.dsh_runtime.turn_runner import kernel_turn_context

    assert kernel_turn_context({"knowledge_document_ids": ["doc-org"], "secret": "x"}) == {
        "knowledge_document_ids": ["doc-org"],
    }
