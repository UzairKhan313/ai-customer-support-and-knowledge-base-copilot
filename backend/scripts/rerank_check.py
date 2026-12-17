"""Compare reranker models on YOUR machine: speed and whether they put the answer first (M39).

Run from the backend/ folder (each model downloads once into models_cache/):

    uv run python -m scripts.rerank_check
    uv run python -m scripts.rerank_check Xenova/ms-marco-MiniLM-L-12-v2 BAAI/bge-reranker-base
"""

import sys
import time
import uuid

from app.core.config import settings
from app.retrieval.dense import RetrievedChunk
from app.retrieval.reranker import RerankerService

QUESTION = "How long is the warranty on the XR-9000?"
ANSWER = "Model XR-9000 specifications: 4K display, HDMI 2.1, and a 24 month limited warranty."
OTHERS = [
    "Our warranty policy: every warranty covers defects. Warranty claims need a receipt.",
    "Safety notice for XR-9000 owners: update the firmware before charging overnight.",
    "Returns are accepted within 30 days of delivery with a receipt.",
    "Standard shipping takes 3 to 5 business days. Express shipping is available.",
]
# A realistic load: 20 chunks of ~300 tokens, like rerank_candidates in production
FILLER = " This section covers general product care and cleaning instructions." * 25


def _chunk(text: str) -> RetrievedChunk:
    return RetrievedChunk(uuid.uuid4(), uuid.uuid4(), "Doc", text, 0, None, None, 0.0)


def check(model_name: str) -> None:
    service = RerankerService(model_name, cache_dir=settings.embedding_cache_dir)
    start = time.perf_counter()
    service.warm_up()
    load_s = time.perf_counter() - start

    ranked = service.rerank(QUESTION, [_chunk(t) for t in [*OTHERS, ANSWER]], top_k=5)
    long_chunks = [_chunk(t + FILLER) for t in [*OTHERS, ANSWER] * 4]
    start = time.perf_counter()
    service.rerank(QUESTION, long_chunks, top_k=8)
    rerank_ms = (time.perf_counter() - start) * 1000

    verdict = "answer first ✓" if ranked[0].content == ANSWER else "answer NOT first ✗"
    print(f"\n{model_name}\n  load {load_s:.1f} s · 20 long chunks {rerank_ms:.0f} ms · {verdict}")
    for hit in ranked:
        print(f"  {hit.score:.3f}  {hit.content[:70]}")


if __name__ == "__main__":
    for name in sys.argv[1:] or [settings.reranker_model, "BAAI/bge-reranker-base"]:
        check(name)
