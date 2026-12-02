"""``utc_iso`` / ``parse_utc_datetime`` 的时间归一契约（2026-12-02）。

背景：027 R3 之后 PanWeiDB 把时间列以 ISO 字符串读回（Mongo 时代是
``datetime`` 对象），而 ``utc_iso`` 原来只判断 ``isinstance(value, datetime)``，
字符串一律返回空串。该函数被 15+ 路由、30 处引用，于是账号组与账号、组织
用户的「更新时间」，以及出站审计、知识文档等表格的时间列集体显示 ``-`` /
``--``。这里锁死三种输入形态都能被正确序列化。
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.api.time_utils import parse_utc_datetime, utc_iso


def test_utc_iso_accepts_panweidb_iso_strings() -> None:
    """PanWeiDB 读回的 ISO 字符串必须能序列化（回归：曾返回空串）。"""
    # 带 UTC 偏移（当前库最常见形态）
    assert utc_iso("2026-12-02 08:07:40.634025+00:00") == "2026-12-02T08:07:40.634025Z"
    # naive 空格串（实测与 epoch 同刻，按 UTC 处理）
    assert utc_iso("2026-09-29 01:46:55.119000") == "2026-09-29T01:46:55.119000Z"
    # 已是 T 分隔 + Z
    assert utc_iso("2026-11-30T09:13:51.180904Z") == "2026-11-30T09:13:51.180904Z"


def test_utc_iso_keeps_datetime_behaviour() -> None:
    """原有 ``datetime`` 入参的行为不能变（naive 视为 UTC、非 UTC 转 UTC）。"""
    assert utc_iso(datetime(2026, 1, 1, 12, 0, 0)) == "2026-01-01T12:00:00Z"
    aware = datetime(2026, 1, 1, 20, 0, 0, tzinfo=timezone.utc)  # UTC+8 的 20:00
    assert utc_iso(aware) == "2026-01-01T20:00:00Z"


def test_utc_iso_empty_for_unusable_values() -> None:
    """空值 / 脏值返回空串，让前端走占位符而不是抛错。"""
    for bad in (None, "", "   ", "not-a-date", 12345):
        assert utc_iso(bad) == ""


def test_parse_utc_datetime_returns_aware_utc() -> None:
    parsed = parse_utc_datetime("2026-09-29 01:46:55.119000")
    assert parsed is not None
    assert parsed.tzinfo is not None
    assert parsed.utcoffset() == timezone.utc.utcoffset(None)
    assert parse_utc_datetime("not-a-date") is None
    assert parse_utc_datetime(None) is None
