from dataclasses import dataclass
from typing import Protocol

import grpc

from task_orchestrator.generated import task_service_pb2, task_service_pb2_grpc


@dataclass(frozen=True)
class ExecutionRequest:
    task_id: str
    attempt_id: str
    task_type: str
    payload: str
    cpu_units: int
    memory_mb: int
    execution_timeout_seconds: int


@dataclass(frozen=True)
class ExecutionResult:
    success: bool
    retryable: bool
    output: str
    error_code: str
    error_message: str
    worker_id: str


@dataclass(frozen=True)
class WorkerHealth:
    worker_id: str
    status: str
    total_cpu_units: int
    available_cpu_units: int
    total_memory_mb: int
    available_memory_mb: int
    active_tasks: int


class WorkerClient(Protocol):
    async def execute(self, request: ExecutionRequest) -> ExecutionResult: ...

    async def health(self) -> WorkerHealth: ...


class GrpcWorkerClient:
    def __init__(self, target: str) -> None:
        self._target = target
        self._channel: grpc.aio.Channel | None = None
        self._stub: task_service_pb2_grpc.WorkerServiceStub | None = None

    async def _get_stub(self) -> task_service_pb2_grpc.WorkerServiceStub:
        if self._channel is None:
            self._channel = grpc.aio.insecure_channel(self._target)
            self._stub = task_service_pb2_grpc.WorkerServiceStub(self._channel)
        assert self._stub is not None
        return self._stub

    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        stub = await self._get_stub()
        response = await stub.ExecuteTask(
            task_service_pb2.TaskRequest(
                task_id=request.task_id,
                attempt_id=request.attempt_id,
                task_type=request.task_type,
                payload=request.payload,
                resources=task_service_pb2.ResourceRequest(
                    cpu_units=request.cpu_units,
                    memory_mb=request.memory_mb,
                ),
                execution_timeout_seconds=request.execution_timeout_seconds,
            ),
            timeout=request.execution_timeout_seconds + 15,
        )
        succeeded = response.status == task_service_pb2.EXECUTION_STATUS_SUCCEEDED
        return ExecutionResult(
            success=succeeded,
            retryable=response.failure.retryable if response.HasField("failure") else False,
            output=response.output,
            error_code=response.failure.code if response.HasField("failure") else "",
            error_message=response.failure.message if response.HasField("failure") else "",
            worker_id=response.worker_id,
        )

    async def health(self) -> WorkerHealth:
        stub = await self._get_stub()
        response = await stub.Health(task_service_pb2.HealthRequest(), timeout=3)
        return WorkerHealth(
            worker_id=response.worker_id,
            status=response.status,
            total_cpu_units=response.total_cpu_units,
            available_cpu_units=response.available_cpu_units,
            total_memory_mb=response.total_memory_mb,
            available_memory_mb=response.available_memory_mb,
            active_tasks=response.active_tasks,
        )

    async def close(self) -> None:
        if self._channel is not None:
            await self._channel.close()
