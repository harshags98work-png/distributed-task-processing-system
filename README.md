# Distributed Task Processing & Resource Scheduling System

[![CI](https://github.com/harshags98work-png/distributed-task-processing-system/actions/workflows/ci.yml/badge.svg)](https://github.com/harshags98work-png/distributed-task-processing-system/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

I built this project to explore a practical systems question: how can an orchestration service keep durable task history while a separate native worker safely controls concurrent CPU and memory usage?

The result is a small cross-language platform with a Python API and scheduler, a C++ execution worker, a versioned gRPC contract, and PostgreSQL persistence. It runs locally as three Docker services and includes tests for priority ordering, retry recovery, resource contention, and Python-to-C++ communication.

## What it demonstrates

- Priority-based task submission and durable execution history
- Bounded exponential retries for retryable worker failures
- C++ resource admission using CPU and memory leases
- Concurrent execution without allowing reservations beyond worker capacity
- Structured gRPC success, failure, status, and health messages
- PostgreSQL persistence with a lightweight SQLite option for local API tests
- Docker Compose startup and GitHub Actions validation

## Architecture

```mermaid
flowchart LR
    Client[API client] -->|REST| API[Python FastAPI orchestrator]
    API -->|tasks and attempts| DB[(PostgreSQL)]
    Scheduler[Priority scheduler] --> DB
    Scheduler -->|gRPC / Protobuf| Worker[C++ worker]
    Worker --> Pool[CPU and memory resource pool]
    Pool --> Jobs[Concurrent task execution]
```

The orchestrator is the source of truth for queue and retry state. The worker is the source of truth for its currently available resources. Each dispatch gets a unique attempt ID so a task's complete retry history remains visible.

## Supported demo tasks

| Type | Payload example | Worker behavior |
|---|---|---|
| `echo` | `hello` | Returns the payload |
| `sum` | `10,20,30` | Parses and totals comma-separated integers |
| `sleep` | `500` | Holds a resource lease for the requested milliseconds |
| `fail` | empty | Returns a retryable failure for recovery testing |

The worker deliberately executes only these controlled task types. It does not run arbitrary shell commands.

## Run the complete system

Requirements: Docker Desktop with Docker Compose.

```bash
git clone https://github.com/harshags98work-png/distributed-task-processing-system.git
cd distributed-task-processing-system
cp .env.example .env
docker compose up --build
```

Open the interactive API documentation at [http://localhost:8000/docs](http://localhost:8000/docs). PostgreSQL listens on port `5432`, the C++ worker on `50051`, and FastAPI on `8000`.

Submit a task:

```bash
curl -X POST http://localhost:8000/api/v1/tasks \
  -H 'Content-Type: application/json' \
  -d '{
    "task_type": "sum",
    "payload": "10,20,30",
    "priority": 10,
    "cpu_units": 1,
    "memory_mb": 128,
    "max_retries": 2
  }'
```

Use the returned task ID to inspect its result and attempt history:

```bash
curl http://localhost:8000/api/v1/tasks/TASK_ID
```

Stop the stack while retaining PostgreSQL data with `docker compose down`. Add `-v` only when you intentionally want to remove the database volume.

## Development and tests

Python 3.11-3.13 is supported for local development.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,proto]'
./scripts/generate_python_proto.sh
ruff check .
pytest --cov=task_orchestrator
```

For a local C++ build, install CMake, Protobuf, and gRPC development packages, then run:

```bash
cmake -S worker -B build/worker
cmake --build build/worker --parallel
ctest --test-dir build/worker --output-on-failure
```

The generated Python protobuf files are committed so a normal install does not require the code generator. Run the generation script after changing the `.proto` contract.

## Repository guide

```text
proto/          Shared gRPC and Protocol Buffers contract
src/            Python API, database models, scheduler, and worker client
worker/         C++ gRPC service and resource pool
tests/          Python API, priority, and retry tests
integration/    Live Python-to-C++ gRPC verification
docs/           Design decisions and operational notes
```

## Current scope

This is a portfolio-scale implementation, not a production queue. It currently runs one scheduler process and one worker service, creates its schema at startup, and provides at-least-once-style attempts rather than exactly-once execution. Production extensions would include database migrations, authentication, worker discovery, metrics, multiple scheduler replicas, and recovery for attempts interrupted by process crashes.

More detail is available in [the architecture notes](docs/architecture.md), [task lifecycle](docs/task-lifecycle.md), [database design](docs/database.md), and [testing guide](docs/testing.md).

## License

MIT License. See [LICENSE](LICENSE).
