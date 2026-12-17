"""M42: save and read what the retrieval pipeline did for each answer."""

import dataclasses
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.retrieval_log import RetrievalLog
from app.retrieval.dense import RetrievedChunk
from app.retrieval.pipeline import RetrievalResult

SNIPPET_CHARS = 160  # enough to recognise a chunk in the Debug panel, small rows


def _snapshot(chunk: RetrievedChunk, rank: int) -> dict[str, Any]:
    snippet = " ".join(chunk.content.split())
    if len(snippet) > SNIPPET_CHARS:
        snippet = snippet[:SNIPPET_CHARS].rsplit(" ", 1)[0] + "…"
    return {
        "rank": rank,
        "chunk_id": str(chunk.chunk_id),
        "document_id": str(chunk.document_id),
        "document_title": chunk.document_title,
        "page_number": chunk.page_number,
        "heading": chunk.heading,
        "score": chunk.score,
        "snippet": snippet,
    }


async def record(
    db: AsyncSession,
    organization_id: uuid.UUID,
    retrieval: RetrievalResult,
    *,
    conversation_id: uuid.UUID | None = None,
    message_id: uuid.UUID | None = None,
    answer_ms: int | None = None,
) -> RetrievalLog:
    """Add the log to the session; the caller commits it together with the answer."""
    search_ranks = {chunk.chunk_id: rank for rank, chunk in enumerate(retrieval.candidates, 1)}
    results = [
        # search_rank: where the chunk was before reranking → shows what the reranker moved
        {**_snapshot(chunk, rank), "search_rank": search_ranks.get(chunk.chunk_id)}
        for rank, chunk in enumerate(retrieval.chunks, 1)
    ]
    log = RetrievalLog(
        organization_id=organization_id,
        conversation_id=conversation_id,
        message_id=message_id,
        question=retrieval.question,
        search_query=retrieval.search_query,
        config=dataclasses.asdict(retrieval.config),
        results=results,
        candidates=[_snapshot(chunk, rank) for rank, chunk in enumerate(retrieval.candidates, 1)],
        timings_ms=retrieval.timings_ms,
        answer_ms=answer_ms,
    )
    db.add(log)
    await db.flush()
    return log


async def get_for_message(
    db: AsyncSession, conversation_id: uuid.UUID, message_id: uuid.UUID
) -> RetrievalLog | None:
    result = await db.execute(
        select(RetrievalLog).where(
            RetrievalLog.conversation_id == conversation_id,
            RetrievalLog.message_id == message_id,
        )
    )
    return result.scalar_one_or_none()
