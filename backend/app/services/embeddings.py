import threading
from collections.abc import Iterable
from functools import lru_cache
from typing import Any, Protocol

from fastapi.concurrency import run_in_threadpool

from app.core.config import settings

# Must match the vector column size in the database (M28): vector(384)
EMBEDDING_DIMENSIONS = 384


class _TextEmbeddingModel(Protocol):
    """What we need from a model: FastEmbed's TextEmbedding (or a fake one in tests)."""

    def embed(self, documents: Iterable[str], batch_size: int = ...) -> Iterable[Any]: ...


class EmbeddingService:
    """
    Turns text into vectors with a LOCAL model (free, no rate limits, data stays on your machine).
    The model loads once, on first use, and is then reused for every call.
    """

    def __init__(
        self,
        model_name: str,
        cache_dir: str | None = None,
        query_instruction: str = "",
        batch_size: int = 32,
        model: _TextEmbeddingModel | None = None,  # tests can pass a fake model
    ) -> None:
        self.model_name = model_name
        self.cache_dir = cache_dir
        self.query_instruction = query_instruction
        self.batch_size = batch_size
        self._model = model
        self._lock = threading.Lock()

    def _get_model(self) -> _TextEmbeddingModel:
        if self._model is None:
            with self._lock:  # two threads asking at once must not load it twice
                if self._model is None:
                    # Heavy import (onnxruntime, numpy) only when embeddings are really needed
                    from fastembed import TextEmbedding

                    self._model = TextEmbedding(self.model_name, cache_dir=self.cache_dir)
        return self._model

    def warm_up(self) -> None:
        """Load the model now (downloads it on first run) instead of on the first request."""
        self.embed_query("warm up")

    # ---------- Sync (CPU work: call from a worker thread) ----------

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """One vector per text, in the same order. Texts are processed in batches."""
        if not texts:
            return []
        vectors = self._get_model().embed(texts, batch_size=self.batch_size)
        return [vector.tolist() for vector in vectors]

    def embed_query(self, text: str) -> list[float]:
        """A search query gets BGE's instruction prefix; stored chunks don't."""
        return self.embed_documents([f"{self.query_instruction}{text}"])[0]

    # ---------- Async wrappers (for FastAPI routes and the worker) ----------

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        return await run_in_threadpool(self.embed_documents, texts)

    async def aembed_query(self, text: str) -> list[float]:
        return await run_in_threadpool(self.embed_query, text)


def embedding_input(text: str, heading: str | None) -> str:
    """
    What we actually embed for a chunk: its section heading + its text.
    Chunk 3 of "Return Policy" may never say "return policy" itself; the heading
    gives it that context ("contextual chunk headers").
    """
    if heading and not text.startswith(heading):
        return f"{heading}\n{text}"
    return text


@lru_cache
def get_embedding_service() -> EmbeddingService:
    """One shared service per process (API or worker), like the DB engine."""
    return EmbeddingService(
        model_name=settings.embedding_model,
        cache_dir=settings.embedding_cache_dir,
        query_instruction=settings.embedding_query_instruction,
        batch_size=settings.embedding_batch_size,
    )
