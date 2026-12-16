from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.token_usage.models import TokenUsageRecord


class TokenUsageRepository:
    def __init__(self, db: Any) -> None:
        self._coll = db.token_usage_logs

    async def insert(self, record: TokenUsageRecord) -> None:
        await self._coll.insert_one(record.model_dump())

    async def upsert_for_billing(self, record: TokenUsageRecord) -> bool:
        """按 request_id 幂等落库；返回 True 表示首次落库（调用方才计费）。

        DLQ 重放与 worker 重试共用同一入口，避免同一 request_id 产生两条日志
        或重复扣点。
        """
        result = await self._coll.update_one(
            {"request_id": str(record.request_id or "")},
            {"$setOnInsert": record.model_dump()},
            upsert=True,
        )
        return bool(getattr(result, "upserted_id", None))

    async def mark_push_result(self, request_id: str, *, status: str, error: str = "") -> None:
        await self._coll.update_one(
            {"request_id": str(request_id or "")},
            {
                "$set": {
                    "push_status": str(status or ""),
                    "push_error": str(error or ""),
                    "updated_at": datetime.now(tz=timezone.utc),
                }
            },
        )
