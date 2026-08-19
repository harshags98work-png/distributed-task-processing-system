import asyncio
import logging
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import grpc
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from task_orchestrator.models import AttemptState, Task, TaskAttempt, TaskState
from task_orchestrator.worker_client import ExecutionRequest, WorkerClient

logger = logging.getLogger(__name__)


class Scheduler:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        worker_client: WorkerClient,
        poll_interval_seconds: float = 0.25,
        max_in_flight: int = 4,
        retry_backoff_seconds: float = 1.0,
    ) -> None:
        self._session_factory = session_factory
        self._worker_client = worker_client
        self._poll_interval = poll_interval_seconds
        self._max_in_flight = max(1, max_in_flight)
        self._retry_backoff = retry_backoff_seconds
        self._stopping = asyncio.Event()

    async def run(self) -> None:
        logger.info("Scheduler loop started")
        in_flight: set[asyncio.Task[None]] = set()
        while not self._stopping.is_set():
            finished = {execution for execution in in_flight if execution.done()}
            in_flight -= finished
            for execution in finished:
                try:
                    await execution
                except Exception:
                    logger.exception("A scheduled dispatch ended unexpectedly")

            if len(in_flight) < self._max_in_flight:
                task = await self._claim_next_task()
                if task is not None:
                    in_flight.add(asyncio.create_task(self._execute_claimed(task)))
                    continue

            with suppress(TimeoutError):
                await asyncio.wait_for(self._stopping.wait(), timeout=self._poll_interval)

        if in_flight:
            await asyncio.gather(*in_flight, return_exceptions=True)
        logger.info("Scheduler loop stopped")

    def stop(self) -> None:
        self._stopping.set()

    async def dispatch_once(self) -> bool:
        task = await self._claim_next_task()
        if task is None:
            return False

        await self._execute_claimed(task)
        return True

    async def _execute_claimed(self, task: Task) -> None:
        attempt_id = str(uuid4())
        attempt_number = task.attempts_made + 1
        await self._start_attempt(task.id, attempt_id, attempt_number)
        request = ExecutionRequest(
            task_id=task.id,
            attempt_id=attempt_id,
            task_type=task.task_type,
            payload=task.payload,
            cpu_units=task.cpu_units,
            memory_mb=task.memory_mb,
            execution_timeout_seconds=task.execution_timeout_seconds,
        )

        try:
            result = await self._worker_client.execute(request)
        except grpc.aio.AioRpcError as exc:
            await self._finish_failure(
                task.id,
                attempt_id,
                worker_id=None,
                error=f"worker_rpc:{exc.code().name}",
                retryable=True,
            )
        except Exception as exc:
            logger.exception("Unexpected dispatch failure for task %s", task.id)
            await self._finish_failure(
                task.id,
                attempt_id,
                worker_id=None,
                error=f"orchestrator_error:{type(exc).__name__}",
                retryable=False,
            )
        else:
            if result.success:
                await self._finish_success(task.id, attempt_id, result.worker_id, result.output)
            else:
                error = f"{result.error_code}:{result.error_message}"
                await self._finish_failure(
                    task.id,
                    attempt_id,
                    worker_id=result.worker_id,
                    error=error,
                    retryable=result.retryable,
                )

    async def _claim_next_task(self) -> Task | None:
        now = datetime.now(UTC)
        async with self._session_factory() as session:
            task = await session.scalar(
                select(Task)
                .where(Task.status == TaskState.QUEUED, Task.available_at <= now)
                .order_by(Task.priority.desc(), Task.created_at.asc())
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if task is None:
                return None
            task.status = TaskState.DISPATCHING
            task.updated_at = now
            await session.commit()
            await session.refresh(task)
            return task

    async def _start_attempt(self, task_id: str, attempt_id: str, attempt_number: int) -> None:
        now = datetime.now(UTC)
        async with self._session_factory() as session:
            task = await session.get(Task, task_id)
            if task is None:
                raise RuntimeError(f"Claimed task {task_id} no longer exists")
            task.status = TaskState.RUNNING
            task.attempts_made = attempt_number
            task.updated_at = now
            session.add(
                TaskAttempt(
                    id=attempt_id,
                    task_id=task_id,
                    attempt_number=attempt_number,
                    status=AttemptState.RUNNING,
                    started_at=now,
                )
            )
            await session.commit()

    async def _finish_success(
        self, task_id: str, attempt_id: str, worker_id: str, output: str
    ) -> None:
        now = datetime.now(UTC)
        async with self._session_factory() as session:
            task = await session.get(Task, task_id)
            attempt = await session.get(TaskAttempt, attempt_id)
            if task is None or attempt is None:
                raise RuntimeError("Task or attempt disappeared while completing execution")
            task.status = TaskState.SUCCEEDED
            task.result = output
            task.error = None
            task.updated_at = now
            attempt.status = AttemptState.SUCCEEDED
            attempt.worker_id = worker_id
            attempt.result = output
            attempt.finished_at = now
            await session.commit()

    async def _finish_failure(
        self,
        task_id: str,
        attempt_id: str,
        worker_id: str | None,
        error: str,
        retryable: bool,
    ) -> None:
        now = datetime.now(UTC)
        async with self._session_factory() as session:
            task = await session.get(Task, task_id)
            attempt = await session.get(TaskAttempt, attempt_id)
            if task is None or attempt is None:
                raise RuntimeError("Task or attempt disappeared while recording failure")
            attempt.status = AttemptState.FAILED
            attempt.worker_id = worker_id
            attempt.error = error
            attempt.finished_at = now
            task.error = error
            task.updated_at = now
            if retryable and task.attempts_made <= task.max_retries:
                task.status = TaskState.QUEUED
                delay = self._retry_backoff * (2 ** (task.attempts_made - 1))
                task.available_at = now + timedelta(seconds=delay)
            else:
                task.status = TaskState.FAILED
            await session.commit()
