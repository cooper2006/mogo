import asyncio

from app.scheduled_tasks import scheduler as scheduler_module


def test_stop_cancels_and_drains_manual_run_tasks(monkeypatch) -> None:
    shutdown_calls: list[bool] = []

    async def fake_shutdown() -> None:
        shutdown_calls.append(True)

    monkeypatch.setattr(
        scheduler_module.scheduled_dsh_execution, "shutdown", fake_shutdown
    )

    async def scenario():
        scheduler = scheduler_module.ScheduledTaskScheduler()
        started = asyncio.Event()

        async def long_run() -> None:
            started.set()
            await asyncio.Event().wait()

        task = asyncio.create_task(long_run())
        scheduler._run_tasks.add(task)
        task.add_done_callback(scheduler._on_run_task_done)
        await started.wait()
        assert len(scheduler._run_tasks) == 1
        await scheduler.stop()
        return task, len(scheduler._run_tasks), scheduler._stopping.is_set()

    task, remaining, stopping = asyncio.run(scenario())
    assert task.cancelled() is True
    assert remaining == 0
    assert stopping is True
    assert shutdown_calls == [True]
