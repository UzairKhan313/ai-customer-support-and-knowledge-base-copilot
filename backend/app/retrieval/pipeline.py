"""
M41: the full retrieval pipeline, used by every chat answer.

    question ─▶ rewrite (M40) ─▶ hybrid search (M38) ─▶ rerank (M39) ─▶ context ─▶ LLM

Each stage can be switched off through `PipelineConfig`, so the same code serves the chat
(everything on, from settings) and the evaluation experiments later (M56: dense only vs
hybrid vs hybrid + rerank ...). Turning a stage off simply skips it:
- use_rewrite=False → the question is searched as typed
- use_keyword=False → dense search only (M32) instead of hybrid
- use_rerank=False  → the search order is kept
"""

import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.tracing import traceable
from app.retrieval.dense import RetrievedChunk, dense_search
from app.retrieval.hybrid import hybrid_search
from app.retrieval.reranker import RerankerService, get_reranker_service
from app.retrieval.rewriter import HistoryMessage, rewrite_query
from app.services.embeddings import EmbeddingService, get_embedding_service
from app.services.llm import LLMService


@dataclass(frozen=True)
class PipelineConfig:
    use_rewrite: bool = True
    use_keyword: bool = True
    use_rerank: bool = True
    top_k: int = 5  # chunks given to the LLM: enough context, small prompt (free-tier limits)
    candidates: int = 20  # chunks the reranker reads before keeping top_k
    max_context_chars: int = 12_000  # ≈ 3,000 tokens of sources at most

    @classmethod
    def from_settings(cls, **overrides) -> "PipelineConfig":
        """The app's configuration (.env); experiments override single stages."""
        config = cls(
            use_rewrite=settings.rewrite_enabled,
            use_keyword=settings.keyword_search_enabled,
            use_rerank=settings.rerank_enabled,
            candidates=settings.rerank_candidates,
            max_context_chars=settings.context_max_chars,
        )
        return cls(**{**config.__dict__, **overrides})


@dataclass(frozen=True)
class RetrievalResult:
    question: str  # as the user typed it
    search_query: str  # after rewriting: what was searched, and what the LLM answers
    chunks: list[RetrievedChunk]  # the context, best first
    timings_ms: dict[str, int] = field(default_factory=dict)  # per stage (logged in M42)
    config: PipelineConfig = field(default_factory=PipelineConfig)  # the stages that ran
    candidates: list[RetrievedChunk] = field(default_factory=list)  # search order, pre-rerank


def build_context(chunks: Sequence[RetrievedChunk], max_chars: int) -> list[RetrievedChunk]:
    """
    The chunks that go into the prompt: best first, no repeated text (the same paragraph
    can live in two documents), and no more than `max_chars` in total so the prompt stays
    inside the LLM's limits. The best chunk is always kept, however long.
    """
    context: list[RetrievedChunk] = []
    seen: set[str] = set()
    used = 0
    for chunk in chunks:
        key = " ".join(chunk.content.lower().split())
        if key in seen:
            continue
        if context and used + len(chunk.content) > max_chars:
            break
        seen.add(key)
        context.append(chunk)
        used += len(chunk.content)
    return context


def _trace_summary(result: "RetrievalResult | None") -> dict:
    """What LangSmith shows for a search: the query, the sources found and the timings."""
    if result is None:  # the search failed: LangSmith records the error itself
        return {}
    return {
        "search_query": result.search_query,
        "config": result.config.__dict__,
        "timings_ms": result.timings_ms,
        "sources": [
            {"document": c.document_title, "score": round(c.score, 4), "text": c.content[:300]}
            for c in result.chunks
        ],
    }


@traceable("retrieve", process_outputs=_trace_summary)
async def retrieve(
    db: AsyncSession,
    organization_id: uuid.UUID,
    question: str,
    history: Sequence[HistoryMessage] = (),
    *,
    config: PipelineConfig | None = None,
    embedder: EmbeddingService | None = None,
    reranker: RerankerService | None = None,
    llm: LLMService | None = None,
) -> RetrievalResult:
    """Run every enabled stage and return the context for the answer."""
    config = config or PipelineConfig.from_settings()
    embedder = embedder or get_embedding_service()
    timings: dict[str, int] = {}

    def lap(stage: str, started: float) -> None:
        timings[stage] = round((time.perf_counter() - started) * 1000)

    # 1. Rewrite a follow-up into a standalone question (no-op for a first message)
    started = time.perf_counter()
    query = question
    if config.use_rewrite and history:
        query = await rewrite_query(question, history, llm=llm)
        lap("rewrite", started)

    # 2. Search: more results than needed when a reranker will pick the best of them.
    # Hybrid always fuses `candidates` results per search: a chunk ranked 3rd by both
    # searches must be able to beat one ranked 1st by only one of them.
    started = time.perf_counter()
    wanted = max(config.candidates, config.top_k) if config.use_rerank else config.top_k
    if config.use_keyword:
        chunks = await hybrid_search(
            db,
            organization_id,
            query,
            top_k=wanted,
            candidates=config.candidates,
            embedder=embedder,
        )
    else:
        chunks = await dense_search(db, organization_id, query, top_k=wanted, embedder=embedder)
    lap("search", started)
    candidates = chunks

    # 3. Rerank the candidates down to top_k
    if config.use_rerank and chunks:
        started = time.perf_counter()
        reranker = reranker or get_reranker_service()
        chunks = await reranker.arerank(query, chunks, top_k=config.top_k)
        lap("rerank", started)
    else:
        chunks = chunks[: config.top_k]

    # 4. What actually goes into the prompt
    context = build_context(chunks, config.max_context_chars)
    return RetrievalResult(question, query, context, timings, config, candidates)
