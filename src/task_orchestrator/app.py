import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from task_orchestrator import __version__
from task_orchestrator.api.routes import router
from task_orchestrator.config import Settings
from task_orchestrator.db import build_database, create_schema
from task_orchestrator.logging_config import configure_logging
from task_orchestrator.scheduler import Scheduler
from task_orchestrator.worker_client import GrpcWorkerClient, WorkerClient


def create_app(
    settings: Settings | None = None,
    worker_client: WorkerClient | None = None,
) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.log_level)
    engine, session_factory = build_database(settings.database_url)
    worker_client = worker_client or GrpcWorkerClient(settings.worker_target)
    scheduler = Scheduler(
        session_factory,
        worker_client,
        poll_interval_seconds=settings.scheduler_poll_interval_seconds,
        max_in_flight=settings.scheduler_max_in_flight,
        retry_backoff_seconds=settings.retry_backoff_seconds,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await create_schema(engine)
        scheduler_task: asyncio.Task | None = None
        if settings.scheduler_enabled:
            scheduler_task = asyncio.create_task(scheduler.run())
        yield
        scheduler.stop()
        if scheduler_task is not None:
            with suppress(asyncio.CancelledError):
                await scheduler_task
        close = getattr(worker_client, "close", None)
        if close is not None:
            await close()
        await engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="Priority task orchestration and execution history API.",
        lifespan=lifespan,
    )
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.worker_client = worker_client
    app.state.scheduler = scheduler
    app.include_router(router)
    return app


app = create_app()
