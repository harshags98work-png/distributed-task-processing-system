import asyncio
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select

from task_orchestrator.models import Task, TaskAttempt, TaskState
from task_orchestrator.scheduler import Scheduler
from task_orchestrator.worker_client import ExecutionRequest, ExecutionResult


def make_task(priority: int, payload: str, max_retries: int = 2) -> Task:
    now = datetime.now(UTC)
    return Task(
        id=str(uuid4()),
        task_type="echo",
        payload=payload,
        priority=priority,
        status=TaskState.QUEUED,
        cpu_units=1,
        memory_mb=128,
        execution_timeout_seconds=30,
        max_retries=max_retries,
        attempts_made=0,
        created_at=now,
        updated_at=now,
        available_at=now,
    )


class RecordingWorker:
    def __init__(self) -> None:
        self.payloads: list[str] = []

    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        self.payloads.append(request.payload)
        return ExecutionResult(True, False, request.payload.upper(), "", "", "worker-a")


class FailThenSucceedWorker:
    def __init__(self) -> None:
        self.calls = 0

    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        self.calls += 1
        if self.calls == 1:
            return ExecutionResult(
                False,
                True,
                "",
                "RESOURCE_WAIT_TIMEOUT",
                "busy",
                "worker-a",
            )
        return ExecutionResult(True, False, "recovered", "", "", "worker-a")


class GatedWorker:
    def __init__(self) -> None:
        self.active = 0
        self.peak_active = 0
        self.two_started = asyncio.Event()
        self.release = asyncio.Event()

    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        self.active += 1
        self.peak_active = max(self.peak_active, self.active)
        if self.active == 2:
            self.two_started.set()
        await self.release.wait()
        self.active -= 1
        return ExecutionResult(True, False, request.payload, "", "", "worker-a")


async def test_scheduler_selects_highest_priority_first(app_bundle) -> None:
    app, _ = app_bundle
    worker = RecordingWorker()
    scheduler = Scheduler(app.state.session_factory, worker, retry_backoff_seconds=0)
    async with app.state.session_factory() as session:
        session.add_all([make_task(1, "low"), make_task(20, "high")])
        await session.commit()

    assert await scheduler.dispatch_once() is True

    assert worker.payloads == ["high"]
    async with app.state.session_factory() as session:
        completed = await session.scalar(select(Task).where(Task.payload == "high"))
        assert completed is not None
        assert completed.status == TaskState.SUCCEEDED
        assert completed.result == "HIGH"


async def test_retryable_failure_creates_second_attempt(app_bundle) -> None:
    app, _ = app_bundle
    worker = FailThenSucceedWorker()
    scheduler = Scheduler(app.state.session_factory, worker, retry_backoff_seconds=0)
    task = make_task(5, "retry", max_retries=1)
    async with app.state.session_factory() as session:
        session.add(task)
        await session.commit()

    assert await scheduler.dispatch_once() is True
    assert await scheduler.dispatch_once() is True

    async with app.state.session_factory() as session:
        stored = await session.get(Task, task.id)
        attempts = list(
            await session.scalars(
                select(TaskAttempt)
                .where(TaskAttempt.task_id == task.id)
                .order_by(TaskAttempt.attempt_number)
            )
        )
        assert stored is not None
        assert stored.status == TaskState.SUCCEEDED
        assert stored.attempts_made == 2
        assert len(attempts) == 2
        assert attempts[0].status == "failed"
        assert attempts[1].status == "succeeded"


async def test_scheduler_dispatches_multiple_tasks_concurrently(app_bundle) -> None:
    app, _ = app_bundle
    worker = GatedWorker()
    scheduler = Scheduler(
        app.state.session_factory,
        worker,
        poll_interval_seconds=0.01,
        max_in_flight=2,
    )
    async with app.state.session_factory() as session:
        session.add_all([make_task(1, "first"), make_task(1, "second")])
        await session.commit()

    scheduler_task = asyncio.create_task(scheduler.run())
    await asyncio.wait_for(worker.two_started.wait(), timeout=1)
    assert worker.peak_active == 2

    worker.release.set()
    scheduler.stop()
    await asyncio.wait_for(scheduler_task, timeout=1)
