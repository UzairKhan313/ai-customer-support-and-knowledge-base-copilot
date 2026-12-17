"""M32: find chunks by MEANING — embed the question, then ask pgvector for the closest chunks."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentStatus
from app.services.embeddings import EmbeddingService, get_embedding_service

DEFAULT_TOP_K = 8


@dataclass(frozen=True)
class RetrievedChunk:
    """One search hit, with everything the answer step needs to quote and cite it."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    content: str
    chunk_index: int
    page_number: int | None
    heading: str | None
    score: float  # cosine similarity: 1 = same meaning, 0 = unrelated


async def dense_search(
    db: AsyncSession,
    organization_id: uuid.UUID,
    query: str,
    *,
    top_k: int = DEFAULT_TOP_K,
    embedder: EmbeddingService | None = None,
) -> list[RetrievedChunk]:
    """The `top_k` chunks of this organization closest in meaning to `query`, best first."""
    query = query.strip()
    if not query:
        return []

    embedder = embedder or get_embedding_service()
    query_vector = await embedder.aembed_query(query)  # adds the BGE search instruction
    return await dense_search_by_vector(db, organization_id, query_vector, top_k=top_k)


async def dense_search_by_vector(
    db: AsyncSession,
    organization_id: uuid.UUID,
    query_vector: list[float],
    *,
    top_k: int = DEFAULT_TOP_K,
) -> list[RetrievedChunk]:
    """The database half of dense_search, for callers that embedded the query already (M38)."""
    # HNSW applies the WHERE filter AFTER the index scan: it finds the ~40 nearest chunks of
    # ALL tenants, then drops other organizations' → a small org could get too few results.
    # Iterative scans (pgvector 0.8+) keep scanning until enough rows pass the filter.
    # SET LOCAL: only for this transaction.
    await db.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))

    # <=> operator; vectors are normalized, so distance = 1 - cosine similarity
    distance = DocumentChunk.embedding.cosine_distance(query_vector).label("distance")
    rows = await db.execute(
        select(DocumentChunk, Document.title, distance)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.organization_id == organization_id,  # tenant isolation: ALWAYS
            Document.status == DocumentStatus.READY,
        )
        .order_by(distance)
        .limit(top_k)
    )
    return [
        RetrievedChunk(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            document_title=title,
            content=chunk.content,
            chunk_index=chunk.chunk_index,
            page_number=chunk.page_number,
            heading=chunk.heading,
            score=round(1 - float(chunk_distance), 4),
        )
        for chunk, title, chunk_distance in rows.all()
    ]
