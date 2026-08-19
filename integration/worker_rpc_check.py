"""Small end-to-end check for the generated Python client and C++ gRPC worker."""

import asyncio
import os
from uuid import uuid4

from task_orchestrator.worker_client import ExecutionRequest, GrpcWorkerClient


def request(task_type: str, payload: str, cpu_units: int = 1) -> ExecutionRequest:
    return ExecutionRequest(
        task_id=str(uuid4()),
        attempt_id=str(uuid4()),
        task_type=task_type,
        payload=payload,
        cpu_units=cpu_units,
        memory_mb=128,
        execution_timeout_seconds=5,
    )


async def wait_until_ready(client: GrpcWorkerClient) -> None:
    last_error: Exception | None = None
    for _ in range(30):
        try:
            health = await client.health()
            assert health.status == "ready"
            return
        except Exception as error:  # The worker can still be starting in CI.
            last_error = error
            await asyncio.sleep(0.25)
    raise RuntimeError("worker did not become ready") from last_error


async def main() -> None:
    client = GrpcWorkerClient(os.getenv("WORKER_TARGET", "localhost:50051"))
    try:
        await wait_until_ready(client)

        echo = await client.execute(request("echo", "cross-language request"))
        total = await client.execute(request("sum", "10,20,30"))
        failure = await client.execute(request("fail", ""))
        concurrent = await asyncio.gather(
            client.execute(request("sleep", "150")),
            client.execute(request("sleep", "150")),
        )

        assert echo.success and echo.output == "cross-language request"
        assert total.success and total.output == "60"
        assert not failure.success and failure.retryable
        assert failure.error_code == "INJECTED_FAILURE"
        assert all(result.success for result in concurrent)
        print("gRPC integration check passed")
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
