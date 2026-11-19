"""回归测试：shutdown_event 必须为全部模块级后台任务声明 global。

2026-11-19 生产缺陷：`shutdown_event` 的 `global` 声明漏了
`_token_usage_reconcile_task`（45683f05 引入该任务时只补了 startup_event 一侧），
而 shutdown 函数体内对该名既有**读取**（`if _token_usage_reconcile_task is not None`）
又有**赋值**（`_token_usage_reconcile_task = None`）。Python 因此把它编译为局部变量，
读取时抛

    UnboundLocalError: cannot access local variable
    '_token_usage_reconcile_task' where it is not associated with a value

导致 uvicorn "Application shutdown failed. Exiting."——容器任何一次停机 /
滚动更新都会以失败收场。本测试用代码对象 (`co_varnames`) 锁死该形态：
任何模块级后台任务名只要出现在 shutdown_event / startup_event 的赋值里，
就必须出现在对应函数的 `global` 声明中，否则测试失败。
"""

from __future__ import annotations

import app.main as main_module

BACKGROUND_TASK_NAMES = (
    "_receipt_gc_task",
    "_memory_decay_task",
    "_orchestration_recovery_task",
    "_token_usage_reconcile_task",
    "_approval_audit_flush_task",
)


def test_module_declares_all_background_tasks() -> None:
    for name in BACKGROUND_TASK_NAMES:
        assert getattr(main_module, name, "missing") is None, (
            f"app.main 必须在模块级声明 {name} = None（shutdown 读取前置条件）"
        )


def test_shutdown_event_has_no_task_locals() -> None:
    code = main_module.shutdown_event.__code__
    leaked = [n for n in BACKGROUND_TASK_NAMES if n in code.co_varnames]
    assert not leaked, (
        f"shutdown_event 把 {leaked} 编译成了局部变量——函数体内存在赋值但"
        f" global 声明缺失，停机时会抛 UnboundLocalError"
    )


def test_startup_event_has_no_task_locals() -> None:
    code = main_module.startup_event.__code__
    leaked = [n for n in BACKGROUND_TASK_NAMES if n in code.co_varnames]
    assert not leaked, (
        f"startup_event 把 {leaked} 编译成了局部变量——任务赋值没有写回模块级，"
        f" shutdown 将永远看到 None（后台任务不会被取消）"
    )
