import asyncio

import pytest
from arq import create_pool
from arq.worker import Worker
from redis.exceptions import RedisError

from app.core.queue import redis_settings
from app.workers.main import WorkerSettings
from app.workers.tasks import ping_task

TEST_QUEUE = "arq:test-queue"  # separate queue: your dev worker never picks these up


def test_ping_task_directly():
    # A job is just an async function: you can call it like one
    result = asyncio.run(ping_task({"job_id": "test", "job_try": 1}, "hello", delay=0))
    assert result == "pong: hello"


def test_ping_task_is_registered():
    assert ping_task in WorkerSettings.functions


def test_job_runs_through_redis():
    """Full round trip: enqueue → Redis → worker runs it → result back."""

    async def scenario():
        try:
            pool = await create_pool(redis_settings(conn_retries=0))
        except (RedisError, OSError):
            return None
        try:
            job = await pool.enqueue_job("ping_task", "via redis", delay=0, _queue_name=TEST_QUEUE)
            worker = Worker(
                functions=[ping_task],
                redis_pool=pool,
                queue_name=TEST_QUEUE,
                burst=True,  # process what's queued, then stop
                handle_signals=False,
                poll_delay=0.1,
            )
            await worker.main()
            return await job.result(timeout=5)
        finally:
            await pool.aclose()

    result = asyncio.run(scenario())
    if result is None:
        pytest.skip("Redis not running (docker compose up -d redis)")
    assert result == "pong: via redis"


def test_ping_endpoint_enqueues(client, auth_headers):
    headers = auth_headers("alice@test.com")

    response = client.post("/api/v1/jobs/ping", headers=headers, json={"message": "hi"})
    if response.status_code == 503:
        pytest.skip("Redis not running")

    assert response.status_code == 202
    job_id = response.json()["job_id"]
    job = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
    assert job["status"] in ("queued", "in_progress", "complete")
