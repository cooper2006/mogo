"""复审 2026-11-19 新A-1 回归：L1 过滤异常时 fail-closed（chat-api 侧）。

评级库查询失败时，个人技能全部隐藏（不可判定即不可见）；
组织技能按 Q2 不裁 L1，仍展示。绝不因 DB 抖动把 L1 泄露给非 owner。
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.api.endpoints import skills as skill_api


@pytest.fixture
def _stub_endpoints(monkeypatch):
    async def personal(*args, **kwargs):
        return [{"id": "personal-1", "name": "Mine", "enabled": True}]

    async def organization(*args, **kwargs):
        return [{"id": "org_skill:1", "name": "Org", "enabled": True, "visibility": "organization"}]

    async def no_status(*args, **kwargs):
        return None

    async def allowed(*args, **kwargs):
        return set(kwargs.get("resource_ids") or ())
    monkeypatch.setattr(skill_api.user_skill_service, "list_skills", personal)
    monkeypatch.setattr(skill_api.organization_skill_adapter, "list_runtime_skills", organization)
    monkeypatch.setattr(skill_api, "attach_environment_status", no_status)
    monkeypatch.setattr(skill_api, "filter_allowed_resource_ids", allowed)
    monkeypatch.setattr(skill_api, "visible_tags", AsyncMock(return_value=([], {})))
    monkeypatch.setattr(
        skill_api.MongoEmployeePolicyResolver, "resolve",
        lambda self, *a, **k: asyncio.sleep(0, result=SimpleNamespace(allows_skill=lambda _id: True)),
    )


def test_l1_filter_failure_hides_personal_skills(monkeypatch, _stub_endpoints):
    """评级库异常 → 个人技能隐藏（fail-closed），组织技能保持可见。"""
    from app.core import db as core_db

    class BrokenCollection:
        def find(self, *args, **kwargs):
            raise RuntimeError("trust_ratings unavailable")

    monkeypatch.setattr(
        core_db, "get_db", lambda: {"trust_ratings": BrokenCollection()}, raising=False
    )
    response = asyncio.run(skill_api.list_selectable_skills(
        user_id="u-1", tenant_id="t-1", scope="all", keyword="", cursor=None, limit=20,
    ))
    ids = [item["id"] for item in response.data["items"]]
    assert "personal-1" not in ids, "评级库异常时个人技能必须隐藏（fail-closed）"
    assert "org_skill:1" in ids, "组织技能按 Q2 不受 L1 裁剪"


def test_l1_filter_normal_hides_only_non_owner_l1(monkeypatch, _stub_endpoints):
    """正常路径：仅隐藏非 owner 的 L1 个人技能。"""
    from app.core import db as core_db

    class _Cursor:
        def __init__(self, rows):
            self.rows = rows

        async def to_list(self, length=None):
            return self.rows

    class RatingsCollection:
        def find(self, filt):
            return _Cursor([
                {"asset_key": "personal-1", "owner_id": "someone-else", "level": "L1"}
            ])

    monkeypatch.setattr(
        core_db, "get_db", lambda: {"trust_ratings": RatingsCollection()}, raising=False
    )
    response = asyncio.run(skill_api.list_selectable_skills(
        user_id="u-1", tenant_id="t-1", scope="all", keyword="", cursor=None, limit=20,
    ))
    ids = [item["id"] for item in response.data["items"]]
    assert "personal-1" not in ids
    assert "org_skill:1" in ids
