import logging
from typing import Any

from app.core.logging import configure_logging
from app.core.queue import redis_settings
from app.workers.tasks import ping_task

logger = logging.getLogger(__name__)


async def startup(ctx: dict[str, Any]) -> None:
    configure_logging()
    logger.info("Worker started")
    # Later: create a DB session factory, load the embedding model once (M27/M29)


async def shutdown(ctx: dict[str, Any]) -> None:
    logger.info("Worker stopped")


class WorkerSettings:
    """What `arq app.workers.main.WorkerSettings` runs."""

    functions = [ping_task]  # every job the worker may run must be listed here
    redis_settings = redis_settings()
    on_startup = startup
    on_shutdown = shutdown
    max_jobs = 4  # jobs processed at the same time
    job_timeout = 600  # seconds; a stuck job is cancelled after 10 min
    keep_result = 3600  # keep results in Redis for 1 hour (for GET /jobs/{id})
