import asyncio
import logging
import uuid
from typing import Any

from arq import Retry
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal
from app.services import ingestion_service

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
