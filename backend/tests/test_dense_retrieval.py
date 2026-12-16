import uuid

import pytest

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.retrieval.dense import dense_search
from app.services.embeddings import EMBEDDING_DIMENSIONS, get_embedding_service

SEARCH = "/api/v1/search"


def _axis(position: int) -> list[float]:
    """Unit vector along one axis: two axes are 'unrelated' (similarity 0), same axis = 1."""
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


class FakeEmbedder:
    """Maps each test query to a fixed vector, so the expected ranking is obvious."""

    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self.vectors = vectors
        self.calls = 0

    async def aembed_query(self, query: str) -> list[float]:
        self.calls += 1
        return self.vectors[query]


def _org_id(client, auth_headers, email: str) -> uuid.UUID:
    return uuid.UUID(client.get("/api/v1/orgs", headers=auth_headers(email)).json()[0]["id"])


def _add_document(
    run_in_db,
    org_id: uuid.UUID,
    chunks: list[tuple[str, list[float]]],
    *,
    title: str = "Return Policy",
    status: DocumentStatus = DocumentStatus.READY,
) -> uuid.UUID:
    async def work(db):
        document = Document(
            organization_id=org_id,
            title=title,
            source_type=DocumentSourceType.TXT,
            status=status,
            chunk_count=len(chunks),
        )
        db.add(document)
        await db.flush()
        for index, (content, vector) in enumerate(chunks):
            db.add(
                DocumentChunk(
                    organization_id=org_id,
                    document_id=document.id,
                    chunk_index=index,
                    content=content,
                    page_number=index + 1,
                    heading="Policies",
                    token_count=len(content) // 4,
                    embedding=vector,
                )
            )
        await db.commit()
        return document.id

    return run_in_db(work)


def _search(run_in_db, org_id: uuid.UUID, query: str, embedder, top_k: int = 8):
    async def work(db):
        return await dense_search(db, org_id, query, top_k=top_k, embedder=embedder)

    return run_in_db(work)


EMBEDDER = FakeEmbedder({"refunds?": _axis(0), "shipping?": _axis(1)})
CHUNKS = [
    ("Refunds are issued within 30 days.", _axis(0)),
    ("We ship worldwide in 5 days.", _axis(1)),
    ("Our office opens at 9am.", _axis(2)),
]


def test_closest_chunk_comes_first(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers, "alice@test.com")
    document_id = _add_document(run_in_db, org, CHUNKS)

    results = _search(run_in_db, org, "shipping?", EMBEDDER)

    assert results[0].content == "We ship worldwide in 5 days."
    assert results[0].score == pytest.approx(1.0)  # same direction = same meaning
    assert results[1].score == pytest.approx(0.0)  # unrelated
    assert [hit.score for hit in results] == sorted((hit.score for hit in results), reverse=True)
    # Everything the answer step needs to cite the source
    assert results[0].document_id == document_id
    assert results[0].document_title == "Return Policy"
    assert (results[0].page_number, results[0].heading, results[0].chunk_index) == (
        2,
        "Policies",
        1,
    )


def test_only_the_organizations_own_chunks(client, auth_headers, run_in_db):
    alice = _org_id(client, auth_headers, "alice@test.com")
    bob = _org_id(client, auth_headers, "bob@test.com")
    _add_document(run_in_db, alice, [("Alice: office hours", _axis(2))])
    # Bob's chunk is a PERFECT match for the query, but it's Bob's
    _add_document(run_in_db, bob, [("Bob's secret refund rules", _axis(0))], title="Bob Doc")

    results = _search(run_in_db, alice, "refunds?", EMBEDDER)

    assert [hit.content for hit in results] == ["Alice: office hours"]


def test_top_k_limits_the_results(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers, "alice@test.com")
    _add_document(run_in_db, org, CHUNKS)

    assert len(_search(run_in_db, org, "refunds?", EMBEDDER, top_k=2)) == 2


def test_documents_that_are_not_ready_are_ignored(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers, "alice@test.com")
    _add_document(
        run_in_db, org, [("Half-processed refund text", _axis(0))], status=DocumentStatus.PROCESSING
    )

    assert _search(run_in_db, org, "refunds?", EMBEDDER) == []


def test_blank_query_returns_nothing_without_embedding(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers, "alice@test.com")
    embedder = FakeEmbedder({})

    assert _search(run_in_db, org, "   ", embedder) == []
    assert embedder.calls == 0


def test_search_endpoint(client, auth_headers, run_in_db, monkeypatch):
    headers = auth_headers("alice@test.com")
    org = _org_id(client, auth_headers, "alice@test.com")
    _add_document(run_in_db, org, CHUNKS)
    monkeypatch.setattr("app.retrieval.dense.get_embedding_service", lambda: EMBEDDER)

    response = client.post(
        SEARCH,
        headers={**headers, "X-Organization-Id": str(org)},
        json={"query": "refunds?", "top_k": 2},
    )

    assert response.status_code == 200
    results = response.json()
    assert len(results) == 2
    assert results[0]["content"] == "Refunds are issued within 30 days."
    assert results[0]["document_title"] == "Return Policy"
    assert "embedding" not in results[0]


def test_search_requires_a_query(client, auth_headers):
    headers = auth_headers("alice@test.com")
    org = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]

    response = client.post(
        SEARCH, headers={**headers, "X-Organization-Id": org}, json={"query": ""}
    )

    assert response.status_code == 422


# ---------- With the real embedding model (M27): meaning, not keywords ----------


@pytest.fixture(scope="module")
def real_embedder():
    service = get_embedding_service()
    try:
        service.warm_up()
    except Exception as error:  # model not downloaded / no internet
        pytest.skip(f"Embedding model not available: {error}")
    return service


def test_real_model_finds_the_answer_by_meaning(client, auth_headers, run_in_db, real_embedder):
    org = _org_id(client, auth_headers, "alice@test.com")
    texts = [
        "Items can be returned within 30 days of delivery for a full refund.",
        "Standard shipping takes 3 to 5 business days.",
        "Our support team is available Monday to Friday, 9am to 6pm.",
    ]
    vectors = real_embedder.embed_documents(texts)
    _add_document(run_in_db, org, list(zip(texts, vectors, strict=True)))

    # No word in common with the returns chunk ("send back", "money back")
    results = _search(
        run_in_db, org, "Can I send something back and get my money back?", real_embedder
    )

    assert results[0].content.startswith("Items can be returned")
