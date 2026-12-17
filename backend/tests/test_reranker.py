import uuid

import pytest

from app.core.config import settings
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.retrieval.dense import RetrievedChunk
from app.retrieval.reranker import RerankerService, get_reranker_service, relevance
from app.services.embeddings import EMBEDDING_DIMENSIONS

SEARCH = "/api/v1/search"


class FakeCrossEncoder:
    """Scores each text by a fixed table, so the expected order is obvious."""

    def __init__(self, logits: dict[str, float]) -> None:
        self.logits = logits
        self.calls: list[tuple[str, list[str]]] = []

    def rerank(self, query: str, documents, batch_size: int = 32):
        documents = list(documents)
        self.calls.append((query, documents))
        return [self.logits.get(text, -10.0) for text in documents]


def _hit(content: str, heading: str | None = None) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid5(uuid.NAMESPACE_DNS, content),
        document_id=uuid.uuid5(uuid.NAMESPACE_DNS, "doc"),
        document_title="Doc",
        content=content,
        chunk_index=0,
        page_number=None,
        heading=heading,
        score=0.03,  # an RRF score from hybrid search
    )


def _service(logits: dict[str, float]) -> tuple[RerankerService, FakeCrossEncoder]:
    model = FakeCrossEncoder(logits)
    return RerankerService("fake", model=model), model


def test_relevance_maps_any_logit_to_0_1():
    assert relevance(0) == 0.5
    assert 0.99 < relevance(8) < 1
    assert 0 < relevance(-8) < 0.01


def test_rerank_reorders_by_relevance_and_keeps_top_k():
    service, _ = _service({"a": -2.0, "b": 5.0, "c": 1.0})

    results = service.rerank("q", [_hit("a"), _hit("b"), _hit("c")], top_k=2)

    assert [hit.content for hit in results] == ["b", "c"]
    assert results[0].score == round(relevance(5.0), 4)  # RRF score replaced
    assert results[0].chunk_id == _hit("b").chunk_id  # everything else unchanged


def test_rerank_reads_the_heading_with_the_chunk():
    service, model = _service({})

    service.rerank("q", [_hit("Send it back within 30 days.", heading="Returns")])

    assert model.calls == [("q", ["Returns\nSend it back within 30 days."])]


def test_rerank_keeps_hybrid_order_on_ties():
    service, _ = _service({"a": 1.0, "b": 1.0})

    assert [hit.content for hit in service.rerank("q", [_hit("a"), _hit("b")])] == ["a", "b"]


def test_rerank_nothing_without_loading_the_model():
    service = RerankerService("model-that-does-not-exist")

    assert service.rerank("q", []) == []
    assert service._model is None


# ---------- POST /search with mode "reranked" ----------


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


class FakeEmbedder:
    async def aembed_query(self, query: str) -> list[float]:
        return _axis(0)


# Hybrid puts "general" first (closest vector); the cross-encoder knows "spec" answers it
GENERAL = "Every product has a warranty. Warranty claims need a receipt."
SPEC = "The XR-9000 warranty lasts 24 months."
OFFICE = "Our office is closed on Sundays."
CROSS_ENCODER = FakeCrossEncoder({SPEC: 6.0, GENERAL: 0.5, OFFICE: -6.0})


@pytest.fixture
def searchable(client, auth_headers, run_in_db, monkeypatch):
    org = uuid.UUID(
        client.get("/api/v1/orgs", headers=auth_headers("alice@test.com")).json()[0]["id"]
    )

    async def work(db):
        document = Document(
            organization_id=org,
            title="Handbook",
            source_type=DocumentSourceType.TXT,
            status=DocumentStatus.READY,
            chunk_count=3,
        )
        db.add(document)
        await db.flush()
        for index, (content, vector) in enumerate(
            [(GENERAL, _axis(0)), (SPEC, _axis(1)), (OFFICE, _axis(2))]
        ):
            db.add(
                DocumentChunk(
                    organization_id=org,
                    document_id=document.id,
                    chunk_index=index,
                    content=content,
                    token_count=10,
                    embedding=vector,
                )
            )
        await db.commit()

    run_in_db(work)
    monkeypatch.setattr("app.retrieval.hybrid.get_embedding_service", lambda: FakeEmbedder())
    monkeypatch.setattr(
        "app.api.v1.search.get_reranker_service",
        lambda: RerankerService("fake", model=CROSS_ENCODER),
    )
    return {**auth_headers("alice@test.com"), "X-Organization-Id": str(org)}


def _contents(client, headers, mode: str, top_k: int = 2) -> list[str]:
    response = client.post(
        SEARCH, headers=headers, json={"query": "XR-9000 warranty?", "mode": mode, "top_k": top_k}
    )
    assert response.status_code == 200
    return [hit["content"] for hit in response.json()]


def test_reranking_changes_the_order_and_improves_the_top_result(client, searchable, monkeypatch):
    monkeypatch.setattr(settings, "rerank_enabled", True)

    assert _contents(client, searchable, "hybrid")[0] == GENERAL
    assert _contents(client, searchable, "reranked") == [SPEC, GENERAL]


def test_reranking_can_be_switched_off(client, searchable, monkeypatch):
    monkeypatch.setattr(settings, "rerank_enabled", False)

    assert _contents(client, searchable, "reranked") == _contents(client, searchable, "hybrid")


# ---------- the real model (skipped if it isn't downloaded) ----------


@pytest.fixture
def real_reranker():
    service = get_reranker_service()
    try:
        service.warm_up()
    except Exception as error:  # model not downloaded / no internet
        pytest.skip(f"Reranker model not available: {error}")
    return service


def test_real_model_puts_the_answer_first(real_reranker):
    chunks = [
        _hit("Every warranty covers defects. Warranty claims need a receipt. Warranty info."),
        _hit("Standard shipping takes 3 to 5 business days."),
        _hit("The XR-9000 comes with a 24 month limited warranty."),
    ]

    results = real_reranker.rerank("How long is the XR-9000 warranty?", chunks, top_k=3)

    assert results[0].content.startswith("The XR-9000 comes with")
    assert results[0].score > results[-1].score
