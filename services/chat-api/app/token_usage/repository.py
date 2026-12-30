from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.token_usage.models import TokenUsageRecord


class TokenUsageRepository:
    def __init__(self, db: Any) -> None:
        self._coll = db.token_usage_logs

    async def insert(self, record: TokenUsageRecord) -> bool:
        """按 request_id 幂等落库；返回 True 表示本次首次写入（调用方才计费）。

        worker 落库、DLQ 重放与重试共用同一入口，避免同一 request_id 产生两条
        日志或重复扣点。
        """
        result = await self._coll.update_one(
            {"request_id": str(record.request_id or "")},
            {"$setOnInsert": record.model_dump()},
            upsert=True,
        )
        return bool(getattr(result, "upserted_id", None))

    async def upsert_for_billing(self, record: TokenUsageRecord) -> bool:
        return await self.insert(record)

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
