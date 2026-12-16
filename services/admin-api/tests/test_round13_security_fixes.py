from __future__ import annotations

import asyncio
import inspect
import urllib.request

import pytest
from fastapi import Depends

from app.api.routes import capability_assets, governance, memories
from app.api.deps import get_current_platform_admin
from app.core.http_limits import MAX_RESPONSE_BYTES
from app.services import external_search_provider as esp


def test_external_search_reads_are_bounded(monkeypatch) -> None:
    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, limit=-1):
            return b"x" * MAX_RESPONSE_BYTES if limit == -1 else b"x" * (limit + 1)

    monkeypatch.setattr(urllib.request, "urlopen", lambda *args, **kwargs: _Response())
    monkeypatch.setattr(esp, "_ssl_context", lambda: None)
    with pytest.raises(ValueError):
        esp._get_json("http://example.com", {})
    with pytest.raises(ValueError):
        esp._post_json("http://example.com", {}, {})


def test_governance_matrix_update_requires_platform_admin() -> None:
    parameter = inspect.signature(governance.update_matrix_cell).parameters["actor"]
    assert isinstance(parameter.default, type(Depends(get_current_platform_admin)))
    assert parameter.default.dependency is get_current_platform_admin


def test_capability_list_is_bounded(monkeypatch) -> None:
    lengths: list[object] = []

    class _Cursor:
        def sort(self, *args, **kwargs):
            return self

        async def to_list(self, length=None):
            lengths.append(length)
            return []

    class _Collection:
        def find(self, *args, **kwargs):
            return _Cursor()

    class _Db:
        def __getitem__(self, name):
            return _Collection()

    monkeypatch.setattr(capability_assets, "get_db", lambda: _Db())
    asyncio.run(capability_assets.list_capabilities_admin(None, None, {"tenant_id": "t1"}))
    assert lengths == [1000]


def test_memories_project_names_scoped_to_page() -> None:
    filters: list[dict] = []

    class _Cursor:
        async def to_list(self, length=None):
            return [{"_id": "p1", "user_id": "u1", "title": "Project"}]

    class _Collection:
        def find(self, flt):
            filters.append(flt)
            return _Cursor()

    class _Db:
        def __getitem__(self, name):
            return _Collection()

    rows = [
        {"scope": "project", "project_id": "p1"},
        {"scope": "global", "project_id": "p2"},
    ]
    mapping = asyncio.run(memories._project_names(_Db(), "t1", rows))
    assert mapping == {("p1", "u1"): "Project"}
    assert filters[0] == {"tenant_id": "t1", "_id": {"$in": ["p1"]}}
    assert asyncio.run(memories._project_names(_Db(), "t1", [{"scope": "global"}])) == {}
    assert len(filters) == 1
