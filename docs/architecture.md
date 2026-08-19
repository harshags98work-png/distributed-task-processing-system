# Architecture

## Component responsibilities

### Python orchestrator

The FastAPI service accepts task requests, validates resource limits, stores tasks and attempts, selects queued work by priority, dispatches gRPC requests, and decides whether a failed attempt should be retried. Keeping these decisions beside the database makes task history easy to inspect.

### C++ worker

The worker implements the shared gRPC service and runs tasks on gRPC's concurrent server threads. Before execution, each request must acquire a CPU-and-memory lease from `ResourcePool`. The lease uses RAII, so resources return to the pool on success, validation failure, or exception.

### PostgreSQL

PostgreSQL stores the durable queue and attempt history. The API tests use SQLite through the same SQLAlchemy models so they stay fast and isolated.

### Protocol Buffers

`proto/task_service.proto` is the contract boundary. Both language implementations are generated from it, including resource requests, task status, structured failures, results, and worker health.

## Scheduling path

1. The API writes a task with status `queued`.
2. The scheduler chooses the highest priority eligible task, breaking ties by creation time.
3. It marks the task `dispatching`, creates a unique attempt, and marks it `running`.
4. The C++ worker waits for enough CPU and memory, then executes a controlled task handler.
5. The orchestrator records the result. Retryable failures return to `queued` with bounded exponential backoff; other failures become terminal.

## Reliability boundary

The implementation records each dispatch as an attempt and therefore uses at-least-once-style semantics. A process failure can occur between a remote side effect and its database update. Task handlers should be idempotent if extended beyond the included demonstrations.

The scheduler claims work sequentially with `FOR UPDATE SKIP LOCKED`, then keeps a bounded set of dispatches in flight. A recovery process for abandoned `dispatching` or `running` tasks is still required before operating multiple scheduler replicas in production.
