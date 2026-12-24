"""Regression: an enterprise org with no org-level allocation uses the user quota."""

from __future__ import annotations

import asyncio

from app.core import quota_policy


class _Collection:
    def __init__(self, rows):
        self.rows = rows

    async def find_one(self, query, sort=None):
        for row in self.rows:
            if all(row.get(key) == value for key, value in query.items()):
                return dict(row)
        return None


class _Db:
    def __init__(self):
        self.organizations = _Collection([{"tenant_id": "t1", "space_type": "enterprise", "org_name": "Acme", "points_unlimited": False}])
        self.quota_alerts = _Collection([])

    def __getitem__(self, name):
        return getattr(self, name, _Collection([]))


def test_unprovisioned_org_total_zero_does_not_block_user_quota(monkeypatch):
    db = _Db()
    monkeypatch.setattr(quota_policy, "get_db", lambda: db)
    monkeypatch.setattr(quota_policy, "ensure_org_quota_policy", lambda *a, **kw: asyncio.sleep(0, result={"period": "monthly", "timezone": "UTC", "total_tokens": 0, "status": "active"}))
    monkeypatch.setattr(quota_policy, "resolve_user_policy", lambda *a, **kw: asyncio.sleep(0, result={"quota_tokens": 100, "period": "monthly", "status": "active"}))
    monkeypatch.setattr(quota_policy, "sum_usage", lambda *a, **kw: asyncio.sleep(0, result=10 if kw.get("user_id") else 25))
    monkeypatch.setattr(quota_policy, "sum_active_overrides", lambda *a, **kw: asyncio.sleep(0, result=0))
    monkeypatch.setattr(quota_policy, "_scoped_layers", lambda *a, **kw: asyncio.sleep(0, result=({}, [])))

    summary = asyncio.run(quota_policy.get_quota_summary("t1", {"_id": "u1", "space_type": "enterprise"}))
    assert summary["unlimited"] is False
    assert summary["orgTotalPoints"] == 0
    assert summary["remainingPoints"] == 90
