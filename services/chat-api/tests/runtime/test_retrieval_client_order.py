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
