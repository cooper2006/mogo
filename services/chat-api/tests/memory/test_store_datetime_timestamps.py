"""Regression test: memory rows may carry MongoDB ``date`` timestamps.

The store's write path persists ``time.time()`` floats, but rows already in
the database can hold MongoDB ``date`` values (e.g. seeded ``seed_mem_*``
documents).  ``_row_to_memory`` used ``float(row.get("created_at"))``,
which raises

    TypeError: float() argument must be a string or a real number, not 'datetime.datetime'

and took down the whole ``/memories`` listing endpoint with **500**.

The read path must therefore accept both representations and normalise
naive datetimes as **UTC wall clock** — the same convention used by
``app.security.session_timeout.epoch_seconds``.  pymongo reads with
``tz_aware=False``, so a stored UTC value comes back as a naive datetime;
calling ``.timestamp()`` directly would interpret it in the *host* local
timezone and shift every timestamp by the UTC offset.
"""

from __future__ import annotations

import datetime as _dt

from app.memory.store import _epoch_float, _row_to_memory


def test_epoch_float_passes_through_float() -> None:
    assert _epoch_float(1_700_000_000.5) == 1_700_000_000.5
    assert _epoch_float(1_700_000_000) == 1_700_000_000.0


def test_epoch_float_handles_none() -> None:
    assert _epoch_float(None) == 0.0


def test_epoch_float_handles_garbage() -> None:
    assert _epoch_float("not-a-number") == 0.0


def test_epoch_float_converts_naive_datetime_as_utc() -> None:
    """Naive datetime == UTC wall clock (not host local time)."""
    naive = _dt.datetime(2026, 11, 17, 6, 0, 0)
    expected = _dt.datetime(2026, 11, 17, 6, 0, 0, tzinfo=_dt.timezone.utc).timestamp()
    assert _epoch_float(naive) == expected


def test_epoch_float_converts_aware_datetime() -> None:
    aware = _dt.datetime(2026, 11, 17, 6, 0, 0, tzinfo=_dt.timezone.utc)
    assert _epoch_float(aware) == aware.timestamp()


def test_epoch_float_converts_plain_date() -> None:
    value = _epoch_float(_dt.date(2026, 11, 17))
    expected = _dt.datetime(2026, 11, 17, tzinfo=_dt.timezone.utc).timestamp()
    assert value == expected


def test_row_to_memory_accepts_datetime_timestamps() -> None:
    """The exact shape that used to 500 the /memories listing."""
    row = {
        "memory_id": "seed_mem_001",
        "content": "c",
        "scope": "personal",
        "owner_id": "u1",
        "tenant_id": "t1",
        "created_at": _dt.datetime(2026, 11, 17, 6, 0, 0),
        "last_accessed_at": _dt.datetime(2026, 11, 17, 9, 0, 0),
    }

    memory = _row_to_memory(row)

    assert memory.created_at == _dt.datetime(2026, 11, 17, 6, 0, 0, tzinfo=_dt.timezone.utc).timestamp()
    assert memory.last_accessed_at == _dt.datetime(2026, 11, 17, 9, 0, 0, tzinfo=_dt.timezone.utc).timestamp()


def test_row_to_memory_still_accepts_float_timestamps() -> None:
    row = {
        "memory_id": "m1",
        "content": "c",
        "scope": "personal",
        "owner_id": "u1",
        "tenant_id": "t1",
        "created_at": 1_700_000_000.0,
        "last_accessed_at": 1_700_000_100.0,
    }

    memory = _row_to_memory(row)

    assert memory.created_at == 1_700_000_000.0
    assert memory.last_accessed_at == 1_700_000_100.0


def test_row_to_memory_defaults_missing_timestamps_to_zero() -> None:
    memory = _row_to_memory({"memory_id": "m1", "content": "c", "tenant_id": "t1"})

    assert memory.created_at == 0.0
    assert memory.last_accessed_at == 0.0
    assert memory.summary_generated_at == 0.0
    assert memory.promotion_requested_at == 0.0
    assert memory.promotion_resolved_at == 0.0
    assert memory.invalidated_at == 0.0
