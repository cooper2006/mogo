from __future__ import annotations
from app.core.tenant import resolve_tenant_id

import asyncio
import logging
from datetime import datetime, timezone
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
        """有序停机：先排空已接收的记录，再取消 worker。"""
        self._running = False
        queue = self._queue
        if self._worker is not None:
            if queue is not None:
                try:
                    await asyncio.wait_for(queue.join(), timeout=8)
                except asyncio.TimeoutError:
                    logger.warning("Pending usage will resume on restart")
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

    @staticmethod
    async def _settle_billing_once(record: TokenUsageRecord) -> bool:
        """按 request_id 原子认领后结算，防止 DLQ 重放重复扣点。

        ``token_usage_logs.billing_settled`` 是唯一结算凭证：只有把它从
        「未结算」CAS 成 True 的调用方才能扣点；结算抛错时回滚认领，
        留给 DLQ 对账重试。
        """
        logs = get_db().token_usage_logs
        request_id = str(record.request_id or "")
        claim = await logs.update_one(
            {"request_id": request_id, "billing_settled": {"$ne": True}},
            {
                "$set": {
                    "billing_settled": True,
                    "billing_settled_at": datetime.now(tz=timezone.utc),
                }
            },
        )
        if not getattr(claim, "matched_count", 0):
            return False
        try:
            await TokenUsageDispatcher._settle_billing(record, first_insert=True)
        except Exception:
            await logs.update_one(
                {"request_id": request_id},
                {"$set": {"billing_settled": False, "billing_settled_at": None}},
            )
            raise
        return True

    async def recover(self) -> None:
        """崩溃恢复入口：把死信队列里未处理的记录重放回 token_usage_logs。

        token_usage_reconciliation_loop 每小时自动调用一次；这里保留同名入口，
        便于运维/启动期主动触发同一套 DLQ 对账。
        """
        await _reconcile_token_usage()

    async def _process(self, record: TokenUsageRecord) -> None:
        """结算并推送一条已落库的用量记录。

        幂等由 ``_settle_billing_once`` 的 ``billing_settled`` 原子认领保证：
        同一 request_id 重试或 DLQ 重放都不会重复扣点。
        """
        repo = TokenUsageRepository(get_db())
        try:
            await self._settle_billing_once(record)
        except Exception as b_err:
            logger.error(f"Failed to process billing for record {record.request_id}: {b_err}")
            # 认领已回滚：转 DLQ，等对账按"补结算"状态重放，避免漏账。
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

    async def _run(self) -> None:
        while True:
            record = await self._queue.get()  # type: ignore[union-attr]
            try:
                await TokenUsageRepository(get_db()).insert(record)
                await self._process(record)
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
            # 首次落库或 billing_status=pending（worker 结算失败转 DLQ）才补结算；
            # 是否扣点由 _settle_billing_once 的 billing_settled 原子认领裁决，
            # 结算成功后 push 异常转 DLQ 的记录不会二次扣点。
            if first_insert or record.get("billing_status") == "pending":
                await TokenUsageDispatcher._settle_billing_once(record_model)
            await db[DLQ_COLLECTION].update_one(
                {"request_id": record["request_id"]},
                {"$set": {"processed": True, "billing_status": "settled"}},
            )
        except Exception as exc:
            logger.error(f"DLQ replay failed for {record.get('request_id')}: {exc}")
            # 保留在 DLQ 以便后续重试
