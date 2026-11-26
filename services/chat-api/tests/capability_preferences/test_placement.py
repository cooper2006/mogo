"""066 偏好 → 插件放置：常驻集合与降级。"""

from __future__ import annotations

import asyncio

from app.capability_preferences.document import parse_document
from app.capability_preferences.placement import plugin_placement, plugin_placement_preference


class FakeStore:
    def __init__(self, *, document=None, error: Exception | None = None) -> None:
        self.document = document
        self.error = error
        self.calls = 0

    async def load(self, tenant_id: str, user_id: str):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.document if self.document is not None else parse_document({})


def test_no_plugin_segment_means_no_opinion():
    assert plugin_placement_preference(parse_document({})) is None
    assert plugin_placement_preference(parse_document({"memory": {"scopes": ["personal"]}})) is None


def test_enabled_plugins_are_resident_by_default():
    document = parse_document({"plugins": {"enabled": ["p1", "p2"]}})
    assert plugin_placement_preference(document) == ("p1", "p2")


def test_deferred_mode_removes_a_plugin_from_the_resident_set():
    document = parse_document({"plugins": {"enabled": ["p1", "p2"], "modes": {"p2": "deferred"}}})
    assert plugin_placement_preference(document) == ("p1",)


def test_all_deferred_is_an_explicit_empty_resident_set():
    document = parse_document({"plugins": {"modes": {"p1": "deferred"}}})
    assert plugin_placement_preference(document) == ()


def test_modes_outside_the_enabled_set_do_not_add_residents():
    document = parse_document({"plugins": {"enabled": ["p1"], "modes": {"p2": "eager"}}})
    assert plugin_placement_preference(document) == ("p1",)


def test_placement_read_degrades_to_none_when_storage_fails():
    store = FakeStore(error=RuntimeError("mongo down"))
    assert asyncio.run(plugin_placement("t1", "u1", store=store)) is None
    assert store.calls == 1


def test_placement_returns_none_without_identity():
    store = FakeStore()
    assert asyncio.run(plugin_placement("", "u1", store=store)) is None
    assert asyncio.run(plugin_placement("t1", "", store=store)) is None
    assert store.calls == 0


def test_placement_reads_the_stored_document():
    store = FakeStore(document=parse_document({"plugins": {"enabled": ["p1"]}}))
    assert asyncio.run(plugin_placement("t1", "u1", store=store)) == ("p1",)
