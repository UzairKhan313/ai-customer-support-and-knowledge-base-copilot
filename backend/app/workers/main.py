import logging
from typing import Any

from arq import cron, func
from fastapi.concurrency import run_in_threadpool

from app.core.database import engine
from app.core.logging import configure_logging
from app.core.queue import redis_settings
from app.core.tracing import configure_tracing
from app.services.embeddings import get_embedding_service
from app.workers.tasks import (
    check_faithfulness_task,
    ingest_document_task,
    ping_task,
    refresh_due_pages_task,
    run_evaluation_task,
    run_experiment_task,
    update_document_task,
)

logger = logging.getLogger(__name__)


async def startup(ctx: dict[str, Any]) -> None:
    configure_logging()
    configure_tracing()  # LangSmith, only if switched on in .env
    # Load the embedding model once, before the first job (takes a few seconds)
    await run_in_threadpool(get_embedding_service().warm_up)
    logger.info("Worker started")


async def shutdown(ctx: dict[str, Any]) -> None:
    await engine.dispose()  # close database connections cleanly
    logger.info("Worker stopped")


class WorkerSettings:
    """What `arq app.workers.main.WorkerSettings` runs."""

    # Every job the worker may run must be listed here
    functions = [
        ping_task,
        ingest_document_task,
        update_document_task,
        # ~5 LLM calls per question, paced for free tiers: allow up to an hour
        func(run_evaluation_task, timeout=3600, max_tries=1),
        # An experiment = up to 3 such runs, one after another
        func(run_experiment_task, timeout=3 * 3600, max_tries=1),
        # One judge call after each answer (M57). No retry: an unchecked answer is fine
        func(check_faithfulness_task, timeout=120, max_tries=1),
    ]
    # Scheduled jobs (M62). It only queues pages that are due, so running it often is cheap.
    # At startup too: a worker that isn't always on would otherwise miss its minute
    cron_jobs = [cron(refresh_due_pages_task, minute=7, run_at_startup=True)]
    redis_settings = redis_settings()
    on_startup = startup
    on_shutdown = shutdown
    max_jobs = 4  # jobs processed at the same time
    job_timeout = 600  # seconds; a stuck job is cancelled after 10 min
    keep_result = 3600  # keep results in Redis for 1 hour (for GET /jobs/{id})
