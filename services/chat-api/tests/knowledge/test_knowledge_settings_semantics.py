from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.enterprise_capabilities.knowledge import wiki_reader


def test_get_knowledge_settings_prefers_tenant_id_over_legacy_main_id(monkeypatch):
    calls: list[dict] = []

    async def fake_find_one(query, *args, **kwargs):
        calls.append(query)
        if 'tenant_id' in query:
            return {'tenant_id': 't1', 'config': {'retrieval': {'wikiEnabled': True}}}
        return {'main_id': 't1', 'config': {'retrieval': {'wikiEnabled': False}}}

    monkeypatch.setattr(wiki_reader, 'get_db', lambda: SimpleNamespace(knowledge_document_settings=SimpleNamespace(find_one=fake_find_one)))
    settings = asyncio.run(wiki_reader.get_knowledge_settings('t1'))
    assert settings['config']['retrieval']['wikiEnabled'] is True
    assert calls[0] == {'tenant_id': 't1', 'kind': 'knowledge'}
    assert len(calls) == 1


def test_get_knowledge_settings_falls_back_to_legacy_main_id(monkeypatch):
    calls: list[dict] = []

    async def fake_find_one(query, *args, **kwargs):
        calls.append(query)
        if 'tenant_id' in query:
            return None
        return {'main_id': 't1', 'config': {'retrieval': {'wikiEnabled': True}}}

    monkeypatch.setattr(wiki_reader, 'get_db', lambda: SimpleNamespace(knowledge_document_settings=SimpleNamespace(find_one=fake_find_one)))
    settings = asyncio.run(wiki_reader.get_knowledge_settings('t1'))
    assert settings['config']['retrieval']['wikiEnabled'] is True
    assert calls == [{'tenant_id': 't1', 'kind': 'knowledge'}, {'main_id': 't1', 'kind': 'knowledge'}]
