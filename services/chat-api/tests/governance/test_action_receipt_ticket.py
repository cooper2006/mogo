"""A4 (2026-11-16 design review): receipts must be able to carry the approval
ticket that authorized the action, and the link must survive persistence.

Full enforcement (mandatory ticket_id + approved-state check at execution)
depends on wiring the 056 approval kernel into production decisions (A3);
this test pins the round-trip so the link cannot silently regress.
"""

import asyncio

from app.governance import action_receipt_store as store_module
from app.governance.action_receipt import ActionReceipt
from app.governance.action_receipt_store import ActionReceiptStore


class _Col:
    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}

    async def update_one(self, flt, update, upsert=False):
        self.rows[flt["idempotency_key"]] = dict(update["$set"])

    async def find_one(self, flt, projection=None, sort=None):
        row = self.rows.get(flt.get("idempotency_key", ""))
        return dict(row) if row else None


class _Db:
    def __init__(self) -> None:
        self._cols: dict[str, _Col] = {}

    def __getitem__(self, name: str) -> _Col:
        return self._cols.setdefault(name, _Col())


def test_ticket_id_survives_persistence_round_trip(monkeypatch) -> None:
    db = _Db()
    monkeypatch.setattr(store_module, "get_db", lambda: db)

    receipt = ActionReceipt(
        action_id="act-1",
        idempotency_key="idem-1",
        status="succeeded",
        ticket_id="ticket-42",
    )
    asyncio.run(ActionReceiptStore().upsert(receipt))

    persisted = db["runtime_action_receipts"].rows["idem-1"]
    assert persisted["ticket_id"] == "ticket-42", "ticket link must be persisted"

    # A fresh store (empty cache) must reload the link from the row.
    loaded = asyncio.run(ActionReceiptStore().find_by_idempotency("idem-1"))
    assert loaded is not None
    assert loaded.ticket_id == "ticket-42"
