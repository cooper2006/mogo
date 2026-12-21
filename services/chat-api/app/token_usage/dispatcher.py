from __future__ import annotations
from app.core.tenant import resolve_tenant_id

import asyncio
import logging
from typing import Optional

from prometheus_client import Counter

from app.core.config import get_settings
from app.core.background_tasks import spawn_background_task
from app.core.db import get_db
from app.token_usage.models import TokenUsageRecord
from app.token_usage.push import TokenUsagePushService
from app.token_usage.repository import TokenUsageRepository


# ── Prometheus 指标 ──────────────────────────────────────────────────────
# registry=None：本模块在 import 期即构造 Counter，而服务专属 CollectorRegistry
# 要到 main.py 的 init_metrics() 才建立；早期版本误用 get_settings().prometheus_registry
# （Settings 并无该属性）会让整个 chat-api 导入即崩。改为先不注册，再由
# register_token_usage_metrics() 在 init_metrics 之后挂到服务 registry，指标才会
# 出现在 /metrics。
metric_queue_full = Counter(
    "mogo_token_usage_queue_full_total",
    "Token usage queue full total count",
    registry=None,
)
metric_persist_failed = Counter(
    "mogo_token_usage_persist_failed_total",
    "Token usage persist failed total count",
    registry=None,
)
metric_dlq_total = Counter(
    "mogo_token_usage_dlq_total",
    "Token usage dead-letter queue total count",
    registry=None,
)


def register_token_usage_metrics(registry) -> None:
    """把用量指标挂到服务专属 CollectorRegistry（须在 init_metrics 之后调用）。

    幂等：重复注册同一同名指标时 prometheus_client 会抛 Duplicated timeseries，
    这里吞掉该异常，保证重复调用/热重载不炸。
    """
    for metric in (metric_queue_full, metric_persist_failed, metric_dlq_total):
        try:
            registry.register(metric)
        except ValueError:
            # 已注册（同名 timeseries）→ 幂等跳过
            pass


logger = logging.getLogger(__name__)

# DLQ 集合名称
DLQ_COLLECTION = "token_usage_dlq"


class TokenUsageDispatcher:
    def __init__(self, *, queue_size: int = 512) -> None:
        self._queue_size = max(int(queue_size or 512), 16)
        self._queue: asyncio.Queue[TokenUsageRecord] | None = None
        self._worker: asyncio.Task | None = None
        self._running = False
        self._push_service = TokenUsagePushService()

    async def start(self) -> None:
        if self._running:
            return
        self._queue = asyncio.Queue(maxsize=self._queue_size)
        self._running = True
        self._worker = asyncio.create_task(self._run())

    async def stop(self) -> None:
        self._running = False
        if self._worker is not None:
            self._worker.cancel()
            try:
                await self._worker
            except BaseException:
                pass
            self._worker = None
        self._queue = None

    async def _try_dlq_append(self, record: TokenUsageRecord, reason: str) -> None:
        """将记录写入 dead-letter queue 并记录指标。"""
        db = get_db()
        try:
            snapshot = record.model_dump()
            snapshot.update(
                {
                    "rejected_at": asyncio.get_event_loop().time(),
                    "reason": reason,
                    "quota_reserved_tokens": int(
                        (record.request_payload or {}).get("quota_reserved_tokens") or 0
                    ),
                    "processed": False,
                    "billing_status": "pending",
                }
            )
            await db[DLQ_COLLECTION].insert_one(snapshot)
            metric_dlq_total.inc()
        except Exception as exc:
            logger.error(
                f"Failed to write record to DLQ: {record.request_id}, error: {exc}"
            )

    async def submit(self, record: TokenUsageRecord) -> bool:
        queue = self._queue
        if not self._running or queue is None:
            return False
        try:
            queue.put_nowait(record)
            return True
        except asyncio.QueueFull:
            metric_queue_full.inc()
            await self._try_dlq_append(record, reason="queue_full")
            return False

    @staticmethod
    async def _settle_billing(record: TokenUsageRecord, *, first_insert: bool) -> None:
        """仅首次落库时结算点数；预扣记录按实际用量做差额修正。"""
        if not first_insert:
            return
        from app.core.billing import settle_points_reservation

        reserved = int((record.request_payload or {}).get("quota_reserved_tokens") or 0)
        await settle_points_reservation(
            resolve_tenant_id(record.tenant_id),
            reserved=reserved,
            actual=int(record.total_tokens or 0),
        )

    async def _run(self) -> None:
        while True:
            record = await self._queue.get()  # type: ignore[union-attr]
            try:
                repo = TokenUsageRepository(get_db())
                first_insert = await repo.upsert_for_billing(record)

                # 同一 request_id 只结算一次；already_logged 时若账已结清仍按幂等跳过
                try:
                    await self._settle_billing(record, first_insert=first_insert)
                except Exception as b_err:
                    logger.error(f"Failed to process billing for record {record.request_id}: {b_err}")
                    if first_insert:
                        # 日志已落库但结算失败：转 DLQ，等对账按"补结算"状态重放，避免漏账。
                        await self._try_dlq_append(
                            record, reason=f"billing_error:{type(b_err).__name__}"
                        )

                if get_settings().DEBUG:
                    logger.debug(
                        "token usage persisted",
                        extra={
                            "event": "token_usage.persisted",
                            "llm_request_id": record.request_id,
                            "stage": record.stage,
                            "trace_id": record.trace_id,
                            "user_id": record.user_id,
                            "total_tokens": record.total_tokens,
                        },
                    )
                push_result = await self._push_service.push(record)
                if push_result.enabled:
                    status = "success" if push_result.pushed else "failed"
                    await repo.mark_push_result(record.request_id, status=status, error=push_result.error)
            except Exception as exc:
                metric_persist_failed.inc()
                await self._try_dlq_append(record, reason=f"persist_error:{type(exc).__name__}")
                # NOTE: do NOT call task_done() here — will be called on successful replay
                continue
            finally:
                self._queue.task_done()  # type: ignore[union-attr]


async def token_usage_reconciliation_loop():
    """定时对账任务：每小时从 DLQ 重放记录到 token_usage_logs。"""
    from app.token_usage.repository import TokenUsageRepository

    while True:
        await asyncio.sleep(3600)  # 每小时对账
        spawn_background_task(_reconcile_token_usage(), name="token-usage-reconcile")


async def _reconcile_token_usage():
    """从 DLQ 重放记录到 token_usage_logs。"""
    from app.core.db import get_db
    from app.token_usage.repository import TokenUsageRepository

    db = get_db()
    dlq_records = await db[DLQ_COLLECTION].find({"processed": False}).to_list(length=100)
    if not dlq_records:
        return

    repo = TokenUsageRepository(get_db())
    for record in dlq_records:
        try:
            # DLQ 存的是扁平子集（billing_error 路径存全量快照，旧数据为子集），
            # 重建为 TokenUsageRecord 再落 token_usage_logs（repo.insert 内部调用
            # record.model_dump()，不能直接传 dict）。
            record_model = TokenUsageRecord(
                request_id=str(record.get("request_id") or ""),
                tenant_id=resolve_tenant_id(record.get("tenant_id")),
                user_id=str(record.get("user_id") or ""),
                session_id=str(record.get("session_id") or ""),
                trace_id=str(record.get("trace_id") or ""),
                stage=str(record.get("stage") or ""),
                model_name=str(record.get("model_name") or ""),
                total_tokens=int(record.get("total_tokens") or 0),
                request_payload={
                    "quota_reserved_tokens": int(record.get("quota_reserved_tokens") or 0)
                },
            )
            # 幂等 upsert：重复重放不会新增第二条日志，也不会重复扣点。
            first_insert = await repo.upsert_for_billing(record_model)
            if first_insert:
                await TokenUsageDispatcher._settle_billing(
                    record_model, first_insert=True
                )
                await db[DLQ_COLLECTION].update_one(
                    {"request_id": record["request_id"]},
                    {"$set": {"processed": True, "billing_status": "settled"}},
                )
            else:
                # 日志已存在：旧 DLQ 数据无状态可查，默认已结算；billing_pending
                # 记录（worker 结算失败转 DLQ）才补结算，补完置 settled。
                known = record.get("billing_status")
                if known == "pending":
                    await TokenUsageDispatcher._settle_billing(
                        record_model, first_insert=True
                    )
                await db[DLQ_COLLECTION].update_one(
                    {"request_id": record["request_id"]},
                    {"$set": {"processed": True, "billing_status": "settled"}},
                )
        except Exception as exc:
            logger.error(f"DLQ replay failed for {record.get('request_id')}: {exc}")
            # 保留在 DLQ 以便后续重试
