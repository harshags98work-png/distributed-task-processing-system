from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from task_orchestrator.models import Task, TaskState
from task_orchestrator.schemas import TaskCreate, TaskDetail, TaskOut, WorkerHealthOut

router = APIRouter()


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session


@router.get("/health/live", tags=["health"])
async def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/worker", response_model=WorkerHealthOut, tags=["health"])
async def worker_health(request: Request) -> WorkerHealthOut:
    try:
        health = await request.app.state.worker_client.health()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Worker is unavailable") from exc
    return WorkerHealthOut.model_validate(health, from_attributes=True)


@router.post("/api/v1/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def submit_task(
    task_input: TaskCreate, session: AsyncSession = Depends(get_session)
) -> Task:
    now = datetime.now(UTC)
    task = Task(
        id=str(uuid4()),
        task_type=task_input.task_type,
        payload=task_input.payload,
        priority=task_input.priority,
        status=TaskState.QUEUED,
        cpu_units=task_input.cpu_units,
        memory_mb=task_input.memory_mb,
        execution_timeout_seconds=task_input.execution_timeout_seconds,
        max_retries=task_input.max_retries,
        attempts_made=0,
        created_at=now,
        updated_at=now,
        available_at=now,
    )
    session.add(task)
    await session.commit()
    await session.refresh(task)
    return task


@router.get("/api/v1/tasks", response_model=list[TaskOut])
async def list_tasks(
    task_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=1000),
    session: AsyncSession = Depends(get_session),
) -> list[Task]:
    query = select(Task)
    if task_status:
        query = query.where(Task.status == task_status)
    result = await session.scalars(query.order_by(desc(Task.created_at)).limit(limit))
    return list(result)


@router.get("/api/v1/tasks/{task_id}", response_model=TaskDetail)
async def get_task(task_id: str, session: AsyncSession = Depends(get_session)) -> Task:
    task = await session.scalar(
        select(Task).where(Task.id == task_id).options(selectinload(Task.attempts))
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task
