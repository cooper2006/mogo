from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from app.core.db import get_db
from app.governance.action_receipt import ActionReceipt
from app.infrastructure.observability.config import log_print

# 内存缓存三张索引只增不减，攻击者可用不同 idempotency_key 撑爆进程内存。
MAX_CACHED_RECEIPTS = 5000


class ActionReceiptStore:
    def __init__(self, running_timeout_seconds: int = 300) -> None:
        self.running_timeout_seconds = max(10, int(running_timeout_seconds))
        self._lock = asyncio.Lock()
        self._by_action_id: Dict[str, ActionReceipt] = {}
        self._by_idempotency: Dict[str, ActionReceipt] = {}
        self._by_business: Dict[str, Dict[str, ActionReceipt]] = {}
        self._collection = "runtime_action_receipts"

    async def find_by_idempotency(self, key: str) -> Optional[ActionReceipt]:
        async with self._lock:
            row = self._by_idempotency.get(key)
            if row:
                return deepcopy(row)
            loaded = await self._load_one({"idempotency_key": key})
            if loaded:
                self._cache(loaded)
                return deepcopy(loaded)
            return None

    async def find_by_action_id(self, action_id: str) -> Optional[ActionReceipt]:
        async with self._lock:
            row = self._by_action_id.get(action_id)
            if row:
                return deepcopy(row)
            loaded = await self._load_one({"action_id": action_id})
            if loaded:
                self._cache(loaded)
                return deepcopy(loaded)
            return None

    async def find_succeeded_by_business_key(self, key: str) -> Optional[ActionReceipt]:
        """Return the latest confirmed receipt for a durable business key.

        This is intentionally separate from attempt idempotency.  Callers
        decide whether a business key should guard future runs; the store only
        persists and retrieves facts.
        """
        normalized = str(key or "").strip()
        if not normalized:
            return None
        async with self._lock:
            cached_rows = [
                row for row in self._by_business.get(normalized, {}).values()
                if row.status == "succeeded"
            ]
            cached = max(cached_rows, key=lambda item: item.updated_at) if cached_rows else None
            loaded = await self._load_latest(
                {"business_key": normalized, "status": "succeeded"},
            )
            if loaded:
                self._cache(loaded)
            latest = max(
                (item for item in (cached, loaded) if item is not None),
                key=lambda item: item.updated_at,
                default=None,
            )
            return deepcopy(latest) if latest is not None else None

    async def count_succeeded_by_business_key(self, key: str) -> int:
        normalized = str(key or "").strip()
        if not normalized:
            return 0
        async with self._lock:
            local_count = sum(
                1 for row in self._by_business.get(normalized, {}).values()
                if row.status == "succeeded"
            )
        try:
            db = get_db()
            database_count = int(await db[self._collection].count_documents({
                "business_key": normalized,
                "status": "succeeded",
            }))
            return max(local_count, database_count)
        except Exception as exc:
            log_print(f"[governance.action_receipt_store.count_succeeded_by_business_key] suppressed {type(exc).__name__}: {exc}", flush=True)
            return local_count

    async def list_succeeded_for_operation(
        self,
        *,
        actor_id: str,
        operation_id: str,
        limit: int = 1000,
    ) -> List[ActionReceipt]:
        """Return confirmed target facts for one actor and semantic action."""
        actor = str(actor_id or "").strip()
        operation = str(operation_id or "").strip()
        if not actor or not operation:
            return []
        query = {
            "actor_id": actor,
            "operation_id": operation,
            "status": "succeeded",
        }
        async with self._lock:
            local = {
                row.action_id: deepcopy(row)
                for row in self._by_action_id.values()
                if row.actor_id == actor
                and row.operation_id == operation
                and row.status == "succeeded"
            }
            loaded = await self._load_many(query, limit=max(1, min(int(limit), 5000)))
            for row in loaded:
                self._cache(row)
                local[row.action_id] = deepcopy(row)
        return sorted(local.values(), key=lambda item: item.updated_at, reverse=True)

    async def upsert(self, receipt: ActionReceipt) -> ActionReceipt:
        async with self._lock:
            receipt.updated_at = datetime.now(tz=timezone.utc)
            self._cache(receipt)
            await self._persist(receipt)
            return deepcopy(receipt)

    def _cache(self, receipt: ActionReceipt) -> None:
        cached = deepcopy(receipt)
        self._by_action_id[receipt.action_id] = cached
        self._by_idempotency[receipt.idempotency_key] = deepcopy(cached)
        business_key = str(receipt.business_key or "").strip()
        if business_key:
            self._by_business.setdefault(business_key, {})[receipt.action_id] = deepcopy(cached)
        self._evict_if_needed()

    def _evict_if_needed(self) -> None:
        # 三张索引同步淘汰最旧 receipt，避免总容量无界增长。
        overflow = len(self._by_action_id) - MAX_CACHED_RECEIPTS
        if overflow <= 0:
            return
        victims = sorted(self._by_action_id.values(), key=lambda item: item.updated_at)[:overflow]
        for row in victims:
            self._by_action_id.pop(row.action_id, None)
            self._by_idempotency.pop(row.idempotency_key, None)
            business_key = str(row.business_key or "").strip()
            if not business_key:
                continue
            bucket = self._by_business.get(business_key)
            if bucket is None:
                continue
            bucket.pop(row.action_id, None)
            if not bucket:
                self._by_business.pop(business_key, None)

    async def recover_stale_running(self) -> int:
        async with self._lock:
            now = datetime.now(tz=timezone.utc)
            changed = 0
            try:
                db = get_db()
                stale_docs = await db[self._collection].find(
                    {
                        "status": "running",
                        "updated_at": {"$lt": (now - timedelta(seconds=self.running_timeout_seconds)).isoformat()},
                    }
                ).to_list(length=500)
                for raw in stale_docs:
                    raw.pop("_id", None)
                    row = ActionReceipt.model_validate(raw)
                    self._cache(row)
            except Exception as exc:
                log_print(
                    f"[governance.action_receipt] recover_stale_running: "
                    f"DB scan failed, falling back to in-memory cache only: {exc}",
                    flush=True,
                )
            for action_id, row in list(self._by_action_id.items()):
                if row.status != "running":
                    continue
                if row.updated_at + timedelta(seconds=self.running_timeout_seconds) < now:
                    if self._has_trustworthy_evidence(row.evidence):
                        row.status = "succeeded"
                    else:
                        row.status = "abandoned"
                    row.updated_at = now
                    self._cache(row)
                    await self._persist(row)
                    changed += 1
            return changed

    async def reconcile_abandoned(self) -> int:
        async with self._lock:
            changed = 0
            for action_id, row in list(self._by_action_id.items()):
                if row.status != "abandoned":
                    continue
                if self._has_trustworthy_evidence(row.evidence):
                    row.status = "succeeded"
                    row.updated_at = datetime.now(tz=timezone.utc)
                    self._cache(row)
                    await self._persist(row)
                    changed += 1
            return changed

    def _has_trustworthy_evidence(self, evidence: dict | None) -> bool:
        evidence = dict(evidence or {})
        if evidence.get("screenshot_hash") and evidence.get("url"):
            return True
        if evidence.get("dom_snippet_hash") and evidence.get("url"):
            return True
        if evidence.get("receipt_id"):
            return True
        return False

    async def _persist(self, receipt: ActionReceipt) -> None:
        try:
            db = get_db()
            await db[self._collection].update_one(
                {"idempotency_key": receipt.idempotency_key},
                {"$set": receipt.model_dump(mode="json")},
                upsert=True,
            )
        except Exception as exc:
            log_print(f"[governance.action_receipt_store] silent exception caught: {exc}", flush=True)

    async def _load_one(self, query: dict) -> Optional[ActionReceipt]:
        try:
            db = get_db()
            row = await db[self._collection].find_one(query)
            if not row:
                return None
            row.pop("_id", None)
            return ActionReceipt.model_validate(row)
        except Exception as exc:
            log_print(f"[governance.action_receipt_store] silent exception caught: {exc}", flush=True)

    async def _load_latest(self, query: dict) -> Optional[ActionReceipt]:
        try:
            db = get_db()
            row = await db[self._collection].find_one(query, sort=[("updated_at", -1)])
            if not row:
                return None
            row.pop("_id", None)
            return ActionReceipt.model_validate(row)
        except Exception as exc:
            log_print(f"[governance.action_receipt_store] silent exception caught: {exc}", flush=True)

    async def _load_many(self, query: dict, *, limit: int) -> List[ActionReceipt]:
        try:
            db = get_db()
            rows = await db[self._collection].find(query).sort("updated_at", -1).limit(limit).to_list(length=limit)
            parsed: List[ActionReceipt] = []
            for row in rows:
                row.pop("_id", None)
                parsed.append(ActionReceipt.model_validate(row))
            return parsed
        except Exception as exc:
            log_print(f"[governance.action_receipt_store] silent exception caught: {exc}", flush=True)
            return []

    async def ensure_indexes(self) -> None:
        try:
            db = get_db()
            coll = db[self._collection]
            await coll.create_index("idempotency_key", unique=True)
            await coll.create_index("action_id", unique=True)
            await coll.create_index([("status", 1), ("updated_at", -1)])
            await coll.create_index([("business_key", 1), ("status", 1), ("updated_at", -1)])
            await coll.create_index([
                ("actor_id", 1), ("operation_id", 1), ("status", 1), ("updated_at", -1),
            ])
        except Exception as exc:
            log_print(f"[governance.action_receipt_store] silent exception caught: {exc}", flush=True)
