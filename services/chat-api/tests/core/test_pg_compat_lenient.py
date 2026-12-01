"""PanWeiDB/openGauss jsonb 数值损坏的容错解析回归（与 admin-api 同步，9751e59d）。

背景：openGauss 3.2 的 ``sum(numeric)`` 在全零/边界分组上偶发产出非法 JSON
数值文本（``-0`` / ``-000…`` / ``:267000…`` / ``NaN`` / ``±Infinity``）。psycopg
的严格 jsonb loader 会在 fetchall 阶段直接 JSONDecodeError，导致整页 500。
chat-api 的 ``PgCollection`` 读路径必须与 admin-api 一样以 ``doc::text`` 取回
并走 ``_loads_jsonb_lenient`` 兜底，避免 172.17.5.96 部署栈（两端同连 PanWeiDB）
的 dashboard / 聚合接口复现同类 500。
"""
from __future__ import annotations

from app.core.pg_compat import PgCollection


def test_loads_jsonb_lenient_keeps_valid_documents() -> None:
    """正常 jsonb 文本必须原样解析，兜底逻辑不得改写合法数据。"""
    assert PgCollection._loads_jsonb_lenient('{"a": 1, "b": -2.5, "c": null}') == {
        "a": 1,
        "b": -2.5,
        "c": None,
    }


def test_loads_jsonb_lenient_cleans_open_gauss_broken_numbers() -> None:
    """openGauss 损坏数值文本归一为 0（否则聚合接口整页 500）。"""
    assert PgCollection._loads_jsonb_lenient('{"n": -000}') == {"n": 0}
    assert PgCollection._loads_jsonb_lenient('{"n": :267000}') == {"n": 0}
    # NaN / ±Infinity 是 Python json 的宽松扩展，必须先归一而非解析成 float
    assert PgCollection._loads_jsonb_lenient('{"n": NaN, "m": -Infinity}') == {"n": 0, "m": 0}


def test_decode_accepts_text_rows_and_none() -> None:
    assert PgCollection._decode('{"a": 1}') == {"a": 1}
    assert PgCollection._decode({"a": 1}) == {"a": 1}
    assert PgCollection._decode(None) == {}
