import asyncio
import logging
import uuid
from typing import Any

from arq import Retry
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal
from app.evaluation import ragas_runner
from app.services import document_update_service, hallucination_check, ingestion_service

logger = logging.getLogger(__name__)


async def ping_task(ctx: dict[str, Any], message: str, delay: float = 1.0) -> str:
    """A tiny job to prove the queue works. `ctx` is provided by ARQ."""
    logger.info("ping_task got %r (job %s, attempt %s)", message, ctx["job_id"], ctx["job_try"])
    await asyncio.sleep(delay)  # pretend to do slow work
    return f"pong: {message}"


async def ingest_document_task(ctx: dict[str, Any], document_id: str) -> str:
    """Process one uploaded file / web page into chunks (M29). Enqueued by the documents API."""
    async with AsyncSessionLocal() as db:
        try:
            status = await ingestion_service.ingest_document(db, uuid.UUID(document_id))
        except IntegrityError as exc:
            # Another job saved identical content at the same moment → try again shortly;
            # the retry finds that document and marks this one as a duplicate
            raise Retry(defer=ctx["job_try"] * 2) from exc
    return status.value if status else "deleted"


async def update_document_task(ctx: dict[str, Any], document_id: str) -> str:
    """Swap in a replaced file or a changed web page (M62). Enqueued by the API and the sweep."""
    async with AsyncSessionLocal() as db:
        try:
            return await document_update_service.update_document(db, uuid.UUID(document_id))
        except IntegrityError as exc:  # same race as in ingest_document_task
            raise Retry(defer=ctx["job_try"] * 2) from exc


async def refresh_due_pages_task(ctx: dict[str, Any]) -> str:
    """Hourly: queue a re-check of every web page not checked for URL_REFRESH_HOURS (M62)."""
    async with AsyncSessionLocal() as db:
        await document_update_service.fail_lost_updates(db)
        claimed = await document_update_service.claim_due_pages(db)
    for document_id in claimed:
        await ctx["redis"].enqueue_job("update_document_task", str(document_id))
    return f"{len(claimed)} queued"


async def run_evaluation_task(ctx: dict[str, Any], run_id: str) -> str:
    """Answer and grade every question of an evaluation run (M55). Enqueued by the API."""
    async with AsyncSessionLocal() as db:
        status = await ragas_runner.run_evaluation(db, uuid.UUID(run_id))
    return status.value if status else "deleted"


async def run_experiment_task(ctx: dict[str, Any], experiment_id: str) -> str:
    """Grade every setup of an experiment, one after another (M56). Enqueued by the API."""
    statuses = await ragas_runner.run_experiment(AsyncSessionLocal, uuid.UUID(experiment_id))
    return ", ".join(status.value if status else "deleted" for status in statuses)


async def check_faithfulness_task(ctx: dict[str, Any], message_id: str, sources: list[str]) -> str:
    """Is every claim of a fresh answer backed by its sources? (M57) Enqueued after answering."""
    async with AsyncSessionLocal() as db:
        verdict = await hallucination_check.check_message(db, uuid.UUID(message_id), sources)
    return verdict.value if verdict else "skipped"
