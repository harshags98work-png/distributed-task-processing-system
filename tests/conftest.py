from collections.abc import AsyncIterator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from task_orchestrator.app import create_app
from task_orchestrator.config import Settings
from task_orchestrator.db import create_schema
from task_orchestrator.worker_client import ExecutionRequest, ExecutionResult, WorkerHealth


class SuccessWorker:
    def __init__(self) -> None:
        self.requests: list[ExecutionRequest] = []

    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        self.requests.append(request)
        return ExecutionResult(True, False, request.payload, "", "", "test-worker")

    async def health(self) -> WorkerHealth:
        return WorkerHealth("test-worker", "ready", 4, 4, 2048, 2048, 0)


@pytest_asyncio.fixture
async def app_bundle(tmp_path):
    database_url = f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    settings = Settings(database_url=database_url, scheduler_enabled=False)
    worker = SuccessWorker()
    app = create_app(settings, worker)
    await create_schema(app.state.engine)
    yield app, worker
    await app.state.engine.dispose()


@pytest_asyncio.fixture
async def client(app_bundle) -> AsyncIterator[AsyncClient]:
    app, _ = app_bundle
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as test_client:
        yield test_client
