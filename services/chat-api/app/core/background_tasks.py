"""进程内后台任务的强引用登记表。

``asyncio.create_task`` 的返回值若无人保存，事件循环只持有弱引用，任务可能在
完成前被 GC。这里统一登记，并在任务结束后回调移除、记录未捕获异常。
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

logger = logging.getLogger(__name__)

_BACKGROUND_TASKS: set[asyncio.Task[Any]] = set()


def _on_task_done(task: asyncio.Task[Any]) -> None:
    _BACKGROUND_TASKS.discard(task)
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        logger.error("background task failed: %s", task.get_name(), exc_info=exc)


def spawn_background_task(
    coro: Coroutine[Any, Any, Any], *, name: str | None = None
) -> asyncio.Task[Any]:
    """创建后台任务并保留强引用，完成后自动移除。"""
    task = asyncio.create_task(coro, name=name)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_on_task_done)
    return task


def pending_background_tasks() -> int:
    """当前仍登记在册的后台任务数（测试/观测用）。"""
    return len(_BACKGROUND_TASKS)
