"""Idle-session sedimentation sweep (2026-11-30).

002 ``SessionEnd`` is the only seam that drives 017 memory sedimentation, and
until now nothing in the product emitted it: every chat session accumulated
with ``ended_at`` null, so ``memories`` froze at the rows written by the
delete-session fallback (audit 2026-11-30: 0/53 sessions ended, last memory
2026-11-04).

This sweep closes the loop without depending on the UI: any session idle past
``MEMORY_IDLE_END_HOURS`` is ended with reason ``idle_timeout``, which emits
``SessionEnd`` and sediments one memory. Two properties make it safe to run
repeatedly:

* idempotency rides on ``end_session``'s own ``ended_at`` guard — an already
  ended session returns unchanged and never sediments twice;
* failures are per-session and logged, so one bad session cannot stall the
  sweep, and a failed sweep never takes the app down.

``MEMORY_IDLE_END_MAX_PER_RUN`` throttles the first runs so a long backlog is
drained gradually instead of flooding the memory list in one pass, and
``MEMORY_IDLE_END_MAX_AGE_DAYS`` (default 7) keeps the sweep on work that is
still current: older sessions are left untouched rather than resurrected.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from app.core.config import get_settings
from app.core.db import get_db

logger = logging.getLogger(__name__)

DEFAULT_IDLE_HOURS = 24
DEFAULT_MAX_PER_RUN = 10
DEFAULT_INTERVAL_SECONDS = 1800
MIN_INTERVAL_SECONDS = 60
DEFAULT_MAX_AGE_DAYS = 7


def _setting(name: str, default: Any) -> Any:
    """Read one setting, falling back to ``default`` when config is unusable."""
    try:
        value = getattr(get_settings(), name, default)
    except Exception:  # config unavailable -> built-in default
        return default
    return default if value is None or value == "" else value


async def sweep_idle_sessions(
    *,
    idle_hours: int | None = None,
    max_per_run: int | None = None,
    max_age_days: int | None = None,
    now: datetime | None = None,
) -> Dict[str, Any]:
    """End up to ``max_per_run`` sessions idle past ``idle_hours``.

    Only sessions touched within the last ``max_age_days`` are eligible: the
    sweep exists to keep *current* work flowing into memory, not to resurrect
    long-abandoned sessions whose content nobody is waiting for. ``0`` removes
    the lower bound and backfills the whole history.

    Returns a small outcome dict for logging/asserts: ``candidates`` scanned,
    ``ended`` sedimented, ``failed`` per-session errors, plus the thresholds
    actually used.
    """
    hours = max(1, int(idle_hours or _setting("MEMORY_IDLE_END_HOURS", DEFAULT_IDLE_HOURS)))
    limit = max(1, int(max_per_run or _setting("MEMORY_IDLE_END_MAX_PER_RUN", DEFAULT_MAX_PER_RUN)))
    if max_age_days is None:
        age_days = int(_setting("MEMORY_IDLE_END_MAX_AGE_DAYS", DEFAULT_MAX_AGE_DAYS))
    else:
        age_days = int(max_age_days)
    age_days = max(0, age_days)
    moment = now or datetime.now(tz=timezone.utc)
    cutoff = moment - timedelta(hours=hours)
    floor = moment - timedelta(days=age_days) if age_days else None
    updated_at_filter: Dict[str, Any] = {"$lt": cutoff}
    if floor is not None:
        updated_at_filter["$gte"] = floor

    db = get_db()
    cursor = (
        db.chat_sessions.find(
            {
                "ended_at": None,
                "updated_at": updated_at_filter,
                "deleted_at": None,
            },
            {"_id": 1, "user_id": 1, "tenant_id": 1, "updated_at": 1},
        )
        .sort("updated_at", 1)
        .limit(limit)
    )
    docs = await cursor.to_list()

    from app.services.session_persistence_service import session_persistence_service

    ended = 0
    failed = 0
    for doc in docs:
        session_id = str(doc.get("_id") or "")
        user_id = str(doc.get("user_id") or "")
        tenant_id = str(doc.get("tenant_id") or "")
        if not session_id or not user_id or not tenant_id:
            failed += 1
            logger.warning(
                "idle-end skipped session without scope",
                extra={"event": "memory.idle_end_skip", "session_id": session_id},
            )
            continue
        try:
            await session_persistence_service.end_session(
                session_id=session_id,
                user_id=user_id,
                tenant_id=tenant_id,
                reason="idle_timeout",
            )
            ended += 1
        except Exception:
            failed += 1
            logger.exception(
                "idle-end failed for session",
                extra={"event": "memory.idle_end_failed", "session_id": session_id},
            )

    return {
        "candidates": len(docs),
        "ended": ended,
        "failed": failed,
        "idle_hours": hours,
        "max_age_days": age_days,
        "cutoff": cutoff.isoformat(),
        "floor": floor.isoformat() if floor is not None else None,
    }


async def idle_end_loop() -> None:
    """Periodically sediment sessions that have gone idle."""
    interval = max(
        MIN_INTERVAL_SECONDS,
        int(_setting("MEMORY_IDLE_END_INTERVAL_SECONDS", DEFAULT_INTERVAL_SECONDS)),
    )
    while True:
        try:
            if bool(_setting("MEMORY_IDLE_END_ENABLED", True)):
                outcome = await sweep_idle_sessions()
                if outcome["ended"] or outcome["failed"]:
                    # structlog 的 stdlib formatter 会丢弃 extra= 键，计数必须写进
                    # message 才能被日志检索到（extra 只保留 event 便于聚合）。
                    logger.info(
                        "memory idle-end sweep ended=%s failed=%s candidates=%s idle_hours=%s max_age_days=%s",
                        outcome["ended"],
                        outcome["failed"],
                        outcome["candidates"],
                        outcome["idle_hours"],
                        outcome["max_age_days"],
                        extra={"event": "memory.idle_end_sweep"},
                    )
        except Exception:
            logger.exception("memory idle-end sweep failed")
        await asyncio.sleep(interval)
