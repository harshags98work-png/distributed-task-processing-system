from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TaskCreate(BaseModel):
    task_type: Literal["echo", "sleep", "sum", "fail"]
    payload: str = Field(default="", max_length=4096)
    priority: int = Field(default=0, ge=-100, le=100)
    cpu_units: int = Field(default=1, ge=1, le=64)
    memory_mb: int = Field(default=128, ge=1, le=131_072)
    execution_timeout_seconds: int = Field(default=30, ge=1, le=600)
    max_retries: int = Field(default=2, ge=0, le=10)


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    task_type: str
    payload: str
    priority: int
    status: str
    cpu_units: int
    memory_mb: int
    execution_timeout_seconds: int
    max_retries: int
    attempts_made: int
    result: str | None
    error: str | None
    created_at: datetime
    updated_at: datetime


class AttemptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    attempt_number: int
    worker_id: str | None
    status: str
    started_at: datetime
    finished_at: datetime | None
    result: str | None
    error: str | None


class TaskDetail(TaskOut):
    attempts: list[AttemptOut]


class WorkerHealthOut(BaseModel):
    worker_id: str
    status: str
    total_cpu_units: int
    available_cpu_units: int
    total_memory_mb: int
    available_memory_mb: int
    active_tasks: int
