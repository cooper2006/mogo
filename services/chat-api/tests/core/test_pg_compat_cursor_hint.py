"""PgCursor 必须提供 MongoDB 子集的 ``hint()``（2026-11-20 回归锁）。

会话列表接口的 owner 路径用 ``cursor.hint([("user_id", 1), ("updated_at", -1),
("_id", -1)])`` 强制走钉住的索引（见
``tests/api/test_session_list_scope.py`` 的 characterization 用例）。PanWeiDB
后端返回的是兼容层的 ``PgCursor``，它原本没有 ``hint()`` —— 调用点一执行就抛
``AttributeError: 'PgCursor' object has no attribute 'hint'``，接口 500
（实测 2026-11-20：12 个请求 500，chat-api 日志 44 条 error）。

这里锁住两件事：

1. ``hint()`` 存在，且返回自身（MongoDB 的链式语义）；
2. 它是**语义 no-op** —— 只记下索引提示，不动过滤 / 排序 / 分页。
   MongoDB 的 hint 只影响执行计划、不改变结果集，兼容层丢弃它才安全。
"""

from __future__ import annotations

from typing import Any

from app.core.pg_compat import PgCursor


def _cursor(filter_: dict[str, Any] | None = None) -> PgCursor:
    # hint() 不触碰 collection，传 None 即可（不连库，纯对象层断言）。
    return PgCursor(None, filter_)  # type: ignore[arg-type]


def test_hint_returns_same_cursor_for_chaining() -> None:
    cursor = _cursor()
    index = [("user_id", 1), ("updated_at", -1), ("_id", -1)]
    assert cursor.hint(index) is cursor
    assert cursor._hint == index


def test_hint_does_not_change_query_semantics() -> None:
    cursor = _cursor({"user_id": "u-1"})
    cursor.sort([("updated_at", -1), ("_id", -1)]).skip(10).limit(5)
    cursor.hint([("user_id", 1)])
    assert cursor._filter == {"user_id": "u-1"}
    assert cursor._sort == [("updated_at", -1), ("_id", -1)]
    assert cursor._skip == 10
    assert cursor._limit == 5
    assert cursor.projection is None


def test_hint_without_arguments_is_accepted() -> None:
    """MongoDB 允许 ``hint(None)``（取消提示）；兼容层不得因此报错。"""
    cursor = _cursor()
    assert cursor.hint(None) is cursor
