from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping

from .schedule import UTC, get_zone


SCHEDULE_VERSION = 2


def _coerce_datetime(value: Any) -> datetime:
    """panweidb 把时间列读成 str，Mongo 读成 datetime；统一成 datetime 再运算。"""
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        text = value.strip()
        if text:
            try:
                return datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                pass
    raise TypeError(f"unsupported wall time value: {value!r}")


def format_wall_datetime(value: datetime | str) -> str:
    return _coerce_datetime(value).replace(tzinfo=None).isoformat(timespec="seconds")


def submitted_wall_time(value: datetime, timezone_name: str) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=None)
    return value.astimezone(get_zone(timezone_name)).replace(tzinfo=None)


def job_wall_time(doc: Mapping[str, Any]) -> datetime:
    value = _coerce_datetime(doc["run_at"])
    if int(doc.get("schedule_version") or 0) >= SCHEDULE_VERSION:
        return value.replace(tzinfo=None)
    # Legacy UI submitted UTC instants; MongoDB returned those values as naive UTC.
    instant = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return instant.astimezone(get_zone(str(doc.get("timezone") or "UTC"))).replace(tzinfo=None)
