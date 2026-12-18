from typing import Any

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings
from arq.jobs import Job, JobStatus

from app.core.config import settings


class QueueUnavailableError(Exception):
    """Redis isn't reachable, so jobs can't be enqueued."""


def redis_settings(conn_retries: int = 5) -> RedisSettings:
    """Redis connection settings, shared by the API and the worker."""
    redis = RedisSettings.from_dsn(settings.redis_url)
    redis.conn_retries = conn_retries
    return redis


# One connection pool for the whole API process (like the DB engine)
_pool: ArqRedis | None = None


async def init_queue() -> None:
    global _pool
    # Few retries: if Redis is down, startup should warn quickly, not hang
    _pool = await create_pool(redis_settings(conn_retries=1))


async def close_queue() -> None:
    global _pool
    if _pool is not None:
        await _pool.aclose()
        _pool = None


def get_redis() -> ArqRedis | None:
    """The shared Redis connection (an ArqRedis is a regular redis.asyncio client), if up."""
    return _pool


def _get_pool() -> ArqRedis:
    if _pool is None:
        raise QueueUnavailableError("The job queue is unavailable, please try again later")
    return _pool


async def enqueue(function_name: str, *args: Any, **kwargs: Any) -> str:
    """Add a job for the worker. Returns the job id. Pass IDs/plain values, not objects."""
    job = await _get_pool().enqueue_job(function_name, *args, **kwargs)
    if job is None:  # only happens if a job with the same _job_id already exists
        raise QueueUnavailableError("This job is already queued")
    return job.job_id


async def get_job_state(job_id: str) -> tuple[JobStatus, bool | None, Any]:
    """(status, success, result). success/result are None until the job completes."""
    job = Job(job_id, redis=_get_pool())
    status = await job.status()
    if status != JobStatus.complete:
        return status, None, None
    info = await job.result_info()
    if info is None:
        return status, None, None
    # A failed job's "result" is the exception object: turn it into text for JSON
    result = info.result if info.success else str(info.result)
    return status, info.success, result
