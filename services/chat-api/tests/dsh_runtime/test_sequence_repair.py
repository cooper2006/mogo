"""Real-Mongo coverage for the opt-in, stopped-writer sequence repair."""

from __future__ import annotations

from datetime import datetime, timedelta

from pymongo import MongoClient

from app.core.ids import new_backend_id
from app.migrations.sequence_repair import _affected_sessions, _repair_session, main


def test_direct_repair_requires_stopped_writer_flag(monkeypatch):
    monkeypatch.delenv("MOGO_SESSION_FIX_WRITES_STOPPED", raising=False)
    assert main() == 2


