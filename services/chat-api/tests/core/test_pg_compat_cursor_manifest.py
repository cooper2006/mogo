"""057 能力清单第二维度：cursor 方法面必须可枚举、且与实现一致。

背景：2026-11-20 会话列表接口 500，根因是 ``PgCursor`` 缺 ``hint()`` 而调用点
（``tests/api/test_session_list_scope.py`` 覆盖的 owner 路径）已经在用。聚合阶段
清单看不到这类缺口，因此本文件锁住三件事：

1. **无幽灵条目**：``SUPPORTED_CURSOR_METHODS`` / ``UNSUPPORTED_CURSOR_METHODS``
   里登记的每个方法，``PgCursor`` 上都必须真的存在；
2. **无遗漏条目**：``PgCursor`` 的公开方法（非 dunder）必须全部登记，否则新增方法
   又会以 ``AttributeError`` 的形式在运行期才暴露；
3. **语义约定**：no-op 集合里的方法返回 self 且不改查询语义；标为不支持的方法
   必须抛 ``PgCompatUnsupported``（而不是 ``AttributeError``）。

同一份断言在 ``document-parser``（同步版）由
``deploy/tests/test_pg_compat_parity.py`` 保证副本一致，故此处只需覆盖异步版。
"""

from __future__ import annotations

import inspect
from typing import Any

import pytest

from app.core.pg_compat import (
    CURSOR_METHOD_NOOP,
    SUPPORTED_CURSOR_METHODS,
    UNSUPPORTED_CURSOR_METHODS,
    PgCompatUnsupported,
    PgCursor,
)


def _cursor(filter_: dict[str, Any] | None = None) -> PgCursor:
    # 这些方法都不触碰 collection，传 None 即可（纯对象层断言，不连库）。
    return PgCursor(None, filter_)  # type: ignore[arg-type]


def _public_methods(cls: type) -> set[str]:
    return {name for name, _ in inspect.getmembers(cls, inspect.isfunction)
            if not name.startswith("_")}


def test_manifest_has_no_phantom_entries() -> None:
    declared = set(SUPPORTED_CURSOR_METHODS) | set(UNSUPPORTED_CURSOR_METHODS)
    actual = _public_methods(PgCursor)
    phantom = declared - actual
    assert not phantom, (
        f"能力清单登记了 PgCursor 上不存在的方法: {sorted(phantom)}；"
        "清单必须描述真实实现，否则扫描器会放行真正缺失的方法"
    )


def test_manifest_covers_every_public_cursor_method() -> None:
    declared = set(SUPPORTED_CURSOR_METHODS) | set(UNSUPPORTED_CURSOR_METHODS)
    actual = _public_methods(PgCursor)
    missing = actual - declared
    assert not missing, (
        f"PgCursor 的公开方法未登记进能力清单: {sorted(missing)}；"
        "057 约定：新增方法必须显式登记为「等价实现 / 显式 no-op / 显式 raise」"
    )


def test_noop_set_is_subset_of_manifest() -> None:
    assert CURSOR_METHOD_NOOP <= set(SUPPORTED_CURSOR_METHODS)
    assert "hint" in CURSOR_METHOD_NOOP, "2026-11-20 回归锁：hint 必须是显式 no-op"


@pytest.mark.parametrize("method", sorted(CURSOR_METHOD_NOOP))
def test_noop_methods_return_self_and_keep_semantics(method: str) -> None:
    cursor = _cursor({"user_id": "u-1"})
    cursor.sort([("updated_at", -1)]).skip(3).limit(7)
    before = dict(cursor._filter), list(cursor._sort), cursor._skip, cursor._limit

    arg = [("user_id", 1)] if method == "hint" else None
    returned = getattr(cursor, method)(arg) if arg is not None else getattr(cursor, method)()
    assert returned is cursor, f"{method}() 必须返回 self（MongoDB 链式语义）"
    assert (dict(cursor._filter), list(cursor._sort), cursor._skip, cursor._limit) == before
    assert cursor._filter == {"user_id": "u-1"}


@pytest.mark.parametrize("method", sorted(UNSUPPORTED_CURSOR_METHODS))
def test_unsupported_methods_raise_pg_compat_unsupported(method: str) -> None:
    cursor = _cursor()
    # 按签名补位（collation(spec) 需要一个参数），避免把「参数不对」误判成「没实现」
    required = [
        p for p in inspect.signature(getattr(PgCursor, method)).parameters.values()
        if p.default is inspect.Parameter.empty
        and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
    ]
    args: tuple[Any, ...] = tuple(None for _ in required[1:])  # 去掉 self
    with pytest.raises(PgCompatUnsupported) as exc:
        getattr(cursor, method)(*args)
    # 错误信息要指向兼容层而不是调用点（这正是「显式 raise」的意义）
    assert "兼容层" in str(exc.value)


def test_manifest_entries_have_explanations() -> None:
    for name, note in {**SUPPORTED_CURSOR_METHODS, **UNSUPPORTED_CURSOR_METHODS}.items():
        assert note.strip(), f"{name} 的语义说明不能为空（057 要求可枚举+可读）"
