"""
M38: hybrid search = meaning (dense, M32) + exact words (keyword, M37), fused with RRF.

Each search alone misses things: dense misses rare codes like "XR-9000", keyword misses
answers worded differently from the question ("get my money back" vs "refund").

Concurrency: one database session can run only ONE query at a time, so the two SQL queries
can't overlap. The slow part that CAN overlap is embedding the question (CPU, in a thread):
it runs while the keyword query runs in the database; then the dense query uses the vector.
"""

import asyncio
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.retrieval.dense import DEFAULT_TOP_K, RetrievedChunk, dense_search_by_vector
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.keyword import keyword_search
from app.services.embeddings import EmbeddingService, get_embedding_service

# How many results each search contributes before fusion. More than top_k, so a chunk
# ranked e.g. 12th by both searches can still make the final list (and M39 reranks ~20).
CANDIDATES_PER_SEARCH = 20


async def hybrid_search(
    db: AsyncSession,
    organization_id: uuid.UUID,
    query: str,
    *,
    top_k: int = DEFAULT_TOP_K,
    candidates: int = CANDIDATES_PER_SEARCH,
    embedder: EmbeddingService | None = None,
) -> list[RetrievedChunk]:
    """The `top_k` best chunks by both searches combined; `score` is the RRF score."""
    query = query.strip()
    if not query:
        return []

    embedder = embedder or get_embedding_service()
    candidates = max(candidates, top_k)

    query_vector, keyword_hits = await asyncio.gather(
        embedder.aembed_query(query),  # thread: overlaps with the keyword query below
        keyword_search(db, organization_id, query, top_k=candidates),
    )
    dense_hits = await dense_search_by_vector(db, organization_id, query_vector, top_k=candidates)

    # Dense first: on an exact RRF tie, the closer-in-meaning chunk wins
    return reciprocal_rank_fusion([dense_hits, keyword_hits], top_k=top_k)
