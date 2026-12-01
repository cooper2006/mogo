"""默认知识源的展示名统一为 MOGO（中英文两个端点）。"""

import asyncio

from app.api.endpoints import knowledge_source_config as endpoint
from app.enterprise_capabilities.knowledge_source import config as source_config


class _EmptyCollection:
    async def find_one(self, _query):
        return None


class _EmptyDb:
    def __getitem__(self, _name):
        return _EmptyCollection()


def test_default_source_display_name_is_mogo(monkeypatch):
    monkeypatch.setattr(source_config, "get_db", lambda: _EmptyDb())

    source = asyncio.run(source_config.get_knowledge_source("tenant-a"))

    assert source == {"mode": "movo", "displayName": "MOGO 知识库"}


def test_current_source_endpoint_uses_mogo_display_name(monkeypatch):
    async def resolve(_authorization):
        return {"tenant_id": "tenant-a"}

    async def source(_tenant_id):
        return {"mode": "movo"}

    monkeypatch.setattr(endpoint, "_resolve_session_user", resolve)
    monkeypatch.setattr(endpoint, "get_knowledge_source", source)

    zh = asyncio.run(endpoint.current_knowledge_source(accept_language="zh-CN"))
    en = asyncio.run(endpoint.current_knowledge_source(accept_language="en-US"))

    assert zh == {"mode": "movo", "displayName": "MOGO 知识库"}
    assert en == {"mode": "movo", "displayName": "MOGO Knowledge Base"}
