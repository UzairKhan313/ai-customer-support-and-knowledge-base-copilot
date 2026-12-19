"""
M39: rerank the hybrid results with a CROSS-ENCODER (a local model, free).

The embedding model (M32) turns the question and each chunk into vectors SEPARATELY, then
compares them: fast enough to search every chunk, but it never reads them side by side.
A cross-encoder reads the question and ONE chunk together and scores how well that chunk
answers it: much more accurate, but far too slow to run on every chunk. So we only use it
on the ~20 best hybrid candidates and keep the top few: retrieve broadly, then rerank.
"""

import math
import threading
from collections.abc import Iterable
from dataclasses import replace
from functools import lru_cache
from typing import Any, Protocol

from fastapi.concurrency import run_in_threadpool

from app.core.config import settings
from app.retrieval.dense import DEFAULT_TOP_K, RetrievedChunk
from app.services.embeddings import embedding_input


class _CrossEncoderModel(Protocol):
    """What we need from a model: FastEmbed's TextCrossEncoder (or a fake one in tests)."""

    def rerank(
        self, query: str, documents: Iterable[str], batch_size: int = ...
    ) -> Iterable[Any]: ...


def relevance(logit: float) -> float:
    """The model's raw score (any number) → 0–1, so one threshold works for any question."""
    return 1 / (1 + math.exp(-logit))


class RerankerService:
    """Loads the cross-encoder once, on first use (or at API startup), then reuses it."""

    def __init__(
        self,
        model_name: str,
        cache_dir: str | None = None,
        batch_size: int = 32,
        model: _CrossEncoderModel | None = None,  # tests can pass a fake model
    ) -> None:
        self.model_name = model_name
        self.cache_dir = cache_dir
        self.batch_size = batch_size
        self._model = model
        self._lock = threading.Lock()

    def _get_model(self) -> _CrossEncoderModel:
        if self._model is None:
            with self._lock:  # two threads asking at once must not load it twice
                if self._model is None:
                    from fastembed.rerank.cross_encoder import TextCrossEncoder

                    self._model = TextCrossEncoder(self.model_name, cache_dir=self.cache_dir)
        return self._model

    def warm_up(self) -> None:
        """Load the model now (downloads it on first run) instead of on the first question."""
        list(self._get_model().rerank("warm up", ["warm up"]))

    def rerank(
        self, query: str, chunks: list[RetrievedChunk], *, top_k: int = DEFAULT_TOP_K
    ) -> list[RetrievedChunk]:
        """The `top_k` chunks that best answer `query`; `score` = relevance from 0 to 1."""
        if not chunks:
            return []
        # Same text the chunk was embedded with: its heading gives the model context
        texts = [embedding_input(chunk.content, chunk.heading) for chunk in chunks]
        logits = self._get_model().rerank(query, texts, batch_size=self.batch_size)
        scored = [
            replace(chunk, score=round(relevance(float(logit)), 4))
            for chunk, logit in zip(chunks, logits, strict=True)
        ]
        # sorted() is stable: on a tie the chunk hybrid search ranked higher stays first
        return sorted(scored, key=lambda chunk: chunk.score, reverse=True)[:top_k]

    async def arerank(
        self, query: str, chunks: list[RetrievedChunk], *, top_k: int = DEFAULT_TOP_K
    ) -> list[RetrievedChunk]:
        # CPU work: in a thread, so other requests keep being served meanwhile
        return await run_in_threadpool(self.rerank, query, chunks, top_k=top_k)


@lru_cache
def get_reranker_service() -> RerankerService:
    """One shared reranker per process (API, and the worker for evaluation runs, M55)."""
    return RerankerService(
        model_name=settings.reranker_model,
        cache_dir=settings.embedding_cache_dir,  # same folder as the embedding model
    )
