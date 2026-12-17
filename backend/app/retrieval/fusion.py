"""
M38: merge several ranked lists into one with Reciprocal Rank Fusion (RRF).

Dense scores (cosine, 0–1) and keyword scores (IDF sums, 0–10+) are on different scales,
so they can't be added. RRF ignores the scores and uses only each chunk's POSITION:

    score(chunk) = Σ over the lists that contain it of 1 / (k + rank)     (rank starts at 1)

A chunk near the top of both lists beats one that is first in only one of them, and k = 60
(the value from the original RRF paper) keeps one first place from dominating everything.
"""

import uuid
from collections.abc import Sequence
from dataclasses import replace

from app.retrieval.dense import RetrievedChunk

RRF_K = 60


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[RetrievedChunk]],
    *,
    k: int = RRF_K,
    top_k: int | None = None,
) -> list[RetrievedChunk]:
    """One list, best first, each chunk once, with its RRF score as `score`."""
    scores: dict[uuid.UUID, float] = {}
    chunks: dict[uuid.UUID, RetrievedChunk] = {}
    for ranking in rankings:
        for rank, chunk in enumerate(ranking, start=1):
            scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1 / (k + rank)
            chunks.setdefault(chunk.chunk_id, chunk)  # keep the first copy seen

    # sorted() is stable: on a tie, the chunk seen first (earlier list, higher rank) wins
    order = sorted(chunks, key=lambda chunk_id: scores[chunk_id], reverse=True)
    if top_k is not None:
        order = order[:top_k]
    return [replace(chunks[chunk_id], score=round(scores[chunk_id], 6)) for chunk_id in order]
