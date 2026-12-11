import asyncio
import math

import numpy as np
import pytest

from app.core.config import settings
from app.services.embeddings import EMBEDDING_DIMENSIONS, EmbeddingService, embedding_input


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))  # vectors are normalized → dot = cosine


# ---------- Pure helpers ----------


def test_embedding_input_adds_heading():
    assert embedding_input("Within 30 days.", "Return Policy") == "Return Policy\nWithin 30 days."


def test_embedding_input_does_not_repeat_heading():
    text = "Return Policy\nWithin 30 days."
    assert embedding_input(text, "Return Policy") == text


def test_embedding_input_without_heading():
    assert embedding_input("Some text", None) == "Some text"


# ---------- Service logic with a fake model (fast, no download) ----------


class FakeModel:
    """Stands in for FastEmbed: vector = [text length, 1.0]."""

    def __init__(self) -> None:
        self.seen: list[str] = []
        self.calls = 0

    def embed(self, documents, batch_size=32):
        self.calls += 1
        for text in documents:
            self.seen.append(text)
            yield np.array([float(len(text)), 1.0])


def test_empty_input_never_touches_the_model():
    model = FakeModel()
    assert EmbeddingService("fake", model=model).embed_documents([]) == []
    assert model.calls == 0


def test_documents_keep_their_order():
    service = EmbeddingService("fake", model=FakeModel())
    assert service.embed_documents(["a", "bbb"]) == [[1.0, 1.0], [3.0, 1.0]]


def test_queries_get_the_instruction_but_documents_dont():
    model = FakeModel()
    service = EmbeddingService("fake", query_instruction="Q: ", model=model)

    service.embed_documents(["stored chunk"])
    asyncio.run(service.aembed_query("user question"))

    assert model.seen == ["stored chunk", "Q: user question"]


# ---------- The real model (skipped if it can't be loaded, e.g. on Windows) ----------


@pytest.fixture(scope="module")
def real_service() -> EmbeddingService:
    service = EmbeddingService(
        settings.embedding_model,
        cache_dir=settings.embedding_cache_dir,
        query_instruction=settings.embedding_query_instruction,
    )
    try:
        service.warm_up()  # first run downloads ~67 MB into backend/models_cache/
    except Exception as exc:  # no internet, or Windows blocking onnxruntime
        pytest.skip(f"Embedding model not available: {exc}")
    return service


def test_vectors_have_384_dimensions(real_service):
    assert len(real_service.embed_query("hello")) == EMBEDDING_DIMENSIONS


def test_vectors_are_normalized(real_service):
    vector = real_service.embed_documents(["Return policy text"])[0]
    assert math.isclose(math.sqrt(sum(x * x for x in vector)), 1.0, abs_tol=1e-3)


def test_similar_meaning_scores_higher(real_service):
    """The whole point of embeddings: meaning, not shared words."""
    question = real_service.embed_query("Can I send back a laptop I bought?")
    returns, office_hours = real_service.embed_documents(
        [
            "Items can be returned within 30 days of delivery for a full refund.",
            "Our office is open Monday to Friday from 9 am to 5 pm.",
        ]
    )
    assert _cosine(question, returns) > _cosine(question, office_hours) + 0.1


def test_same_text_gives_the_same_vector(real_service):
    first, second = real_service.embed_documents(["Shipping is free.", "Shipping is free."])
    assert _cosine(first, second) > 0.999
