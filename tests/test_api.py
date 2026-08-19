from httpx import AsyncClient


async def test_submit_and_read_task(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/tasks",
        json={
            "task_type": "sum",
            "payload": "10,20,30",
            "priority": 5,
            "cpu_units": 2,
            "memory_mb": 256,
        },
    )
    assert response.status_code == 201
    created = response.json()
    assert created["status"] == "queued"
    assert created["priority"] == 5

    detail = await client.get(f"/api/v1/tasks/{created['id']}")
    assert detail.status_code == 200
    assert detail.json()["attempts"] == []


async def test_list_filter_and_not_found(client: AsyncClient) -> None:
    await client.post("/api/v1/tasks", json={"task_type": "echo", "payload": "hello"})

    queued = await client.get("/api/v1/tasks", params={"status": "queued"})
    missing = await client.get("/api/v1/tasks/not-real")

    assert queued.status_code == 200
    assert len(queued.json()) == 1
    assert missing.status_code == 404


async def test_worker_health(client: AsyncClient) -> None:
    response = await client.get("/health/worker")

    assert response.status_code == 200
    assert response.json()["worker_id"] == "test-worker"
    assert response.json()["available_cpu_units"] == 4
