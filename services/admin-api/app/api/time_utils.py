from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def parse_utc_datetime(value: Any) -> datetime | None:
    """把任意时间输入归一成 UTC aware ``datetime``；无法识别返回 ``None``。

    027 R3 之后 PanWeiDB 把时间列以 **ISO 字符串**读回（Mongo 时代是
    ``datetime`` 对象），而大量路由的序列化函数只判断 ``isinstance(value,
    datetime)``，于是字符串一律落到「空值」分支。表现是各处表格的时间列
    显示 ``-`` / ``--``：账号组与账号、组织用户的「更新时间」，出站审计、
    记忆治理等（2026-12-02 实测 ``updatedAt = ''``）。

    接受的形态：
    * ``datetime``（naive 视为 UTC）；
    * ISO 字符串，带 ``+00:00`` / ``Z`` / 其他偏移，或 naive 空格串
      （``2026-09-29 01:46:55.119000``，实测与 epoch 同刻，按 UTC 处理）。
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        normalized = value
        if normalized.tzinfo is None:
            normalized = normalized.replace(tzinfo=timezone.utc)
        return normalized.astimezone(timezone.utc)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    return None


def utc_iso(value: Any) -> str:
    """UTC ISO8601（``...Z``）；无法解析返回空串（前端据此显示占位符）。

    走 :func:`parse_utc_datetime` 而不是只看 ``datetime``：PanWeiDB 返回的
    ISO 字符串此前被判成不可识别，导致 30 处调用点的时间列集体退化成 ``-``。
    """
    normalized = parse_utc_datetime(value)
    if normalized is None:
        return ""
    return normalized.isoformat().replace("+00:00", "Z")
