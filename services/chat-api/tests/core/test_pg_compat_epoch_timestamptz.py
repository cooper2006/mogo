"""映射列 TIMESTAMPTZ 写入必须把 epoch float 转成 aware datetime（2026-12-02 回归锁）。

``store.save`` 把 ``created_at`` / ``last_accessed_at`` / ``archived_at`` 以
epoch float 写进 doc；这些键在 ``column_map`` 映射到 TIMESTAMPTZ 列，
``_column_param_sql`` 生成 ``%s::timestamptz``。psycopg3 把 float 适配成
double precision，openGauss/PanWeiDB 不允许 ``double precision::timestamptz``
（``CannotCoerce``），导致新记忆写入整条失败——017 沉淀链路因此停摆。
本测试锁住绑定值归一化：数字 epoch → UTC aware datetime，其它类型原样。
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.core.pg_compat import _column_param_sql, _column_param_value


def test_epoch_float_normalized_to_aware_datetime() -> None:
    value = _column_param_value("last_accessed_at", 1794102973.4541883)
    assert isinstance(value, datetime)
    assert value.tzinfo is not None
    # datetime 只到微秒，_epoch float 有纳秒余量，用微秒级容差。
    assert abs(value.timestamp() - 1794102973.4541883) < 1e-6


def test_epoch_int_normalized_too() -> None:
    value = _column_param_value("archived_at", 1_794_102_973)
    assert isinstance(value, datetime)
    assert value.tzinfo == timezone.utc
    assert value.timestamp() == 1_794_102_973


def test_non_epoch_values_pass_through() -> None:
    # ISO 字符串 / datetime 仍由 psycopg3 直接绑定，不应被改写。
    stamp = datetime.now(tz=timezone.utc)
    assert _column_param_value("last_accessed_at", "2026-01-01T00:00:00Z") == "2026-01-01T00:00:00Z"
    assert _column_param_value("last_accessed_at", stamp) is stamp
    # bool 是 int 子类，绝不能当成 epoch。
    assert _column_param_value("last_accessed_at", True) is True


def test_mapping_column_sql_still_casts_timestamptz() -> None:
    # 归一化发生在绑定值，SQL 的强转保持不变。
    assert _column_param_sql("last_accessed_at") == "%s::timestamptz"
