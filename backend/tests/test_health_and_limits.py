"""M58: the health check (used by uptime monitors / deploys) and the real Redis rate limiter."""

import asyncio
import uuid

import pytest
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import RedisRateLimiter
from app.main import app


def test_health_reports_the_database(client):
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "environment": settings.app_env, "db": "ok"}


def test_health_is_503_when_the_database_is_down(client):
    class BrokenSession:
        async def execute(self, *args, **kwargs):
            raise OSError("connection refused")

    async def broken_db():
        yield BrokenSession()

    app.dependency_overrides[get_db] = broken_db  # the `client` fixture clears overrides

    response = client.get("/api/v1/health")

    assert response.status_code == 503  # a load balancer stops sending traffic here
    assert response.json()["status"] == "degraded" and response.json()["db"] == "error"


def test_redis_rate_limiter_counts_per_minute(monkeypatch):
    """Against a real Redis (skipped if it isn't running): the 3rd hit over a limit of 2."""

    async def scenario() -> list[int | None] | None:
        redis = Redis.from_url(settings.redis_url)
        try:
            await redis.ping()
        except (RedisConnectionError, OSError):
            return None
        monkeypatch.setattr("app.core.rate_limit.get_redis", lambda: redis)
        key = f"rl:test:{uuid.uuid4()}"
        try:
            limiter = RedisRateLimiter()
            return [await limiter.hit(key, 2) for _ in range(3)]
        finally:
            await redis.delete(key)
            await redis.aclose()

    results = asyncio.run(scenario())
    if results is None:
        pytest.skip("Redis not running (docker compose up -d redis)")

    first, second, third = results
    assert first is None and second is None  # within the limit: allowed
    assert third is not None and 1 <= third <= 60  # over it: retry after (seconds)
