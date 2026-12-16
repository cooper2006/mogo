"""Round 20: admin offset caps and perf KPI endpoint cardinality."""

from __future__ import annotations

import asyncio
import inspect
from pathlib import Path

from app.api.routes import analytics, topic_admission
from app.common.perf_kpi import PERF_MAX_ENDPOINT_KEYS, RequestKPIStore


def _query_le(func, name: str):
    default = inspect.signature(func).parameters[name].default
    for meta in getattr(default, "metadata", []):
        le = getattr(meta, "le", None)
        if le is not None:
            return le
    return None


def test_admin_offsets_are_bounded() -> None:
    assert _query_le(analytics.list_token_usage, "offset") == analytics.MAX_ANALYTICS_OFFSET
    assert _query_le(topic_admission.read_rules, "offset") == topic_admission.MAX_TOPIC_RULES_OFFSET


async def _leave(store, endpoints) -> None:
    for endpoint in endpoints:
        await store.leave_request(endpoint, "GET", 1.0, status=200)


def test_admin_request_kpi_store_endpoint_keys_are_bounded() -> None:
    assert PERF_MAX_ENDPOINT_KEYS == 256
    store = RequestKPIStore(max_endpoint_keys=2)
    asyncio.run(_leave(store, ["/a", "/b", "/c"]))
    assert len(store._latency_buckets) == 2
    assert "/a|GET" in store._latency_buckets
    assert "/c|GET" not in store._latency_buckets


def test_perf_kpi_copies_match_common_source() -> None:
    services = Path(__file__).resolve().parents[2]
    source = (services / "common" / "perf_kpi.py").read_bytes()
    for relative in (
        "admin-api/app/common/perf_kpi.py",
        "chat-api/app/common/perf_kpi.py",
        "document-parser/app/common/perf_kpi.py",
    ):
        assert (services / relative).read_bytes() == source, relative
