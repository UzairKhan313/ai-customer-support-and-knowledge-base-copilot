import uuid

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.retrieval.dense import RetrievedChunk
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.hybrid import hybrid_search
from app.services.embeddings import EMBEDDING_DIMENSIONS

SEARCH = "/api/v1/search"


# ---------- RRF on mock rankings (no database) ----------


def _hit(name: str, score: float = 0.5) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid5(uuid.NAMESPACE_DNS, name),
        document_id=uuid.uuid5(uuid.NAMESPACE_DNS, "doc"),
        document_title="Doc",
        content=name,
        chunk_index=0,
        page_number=None,
        heading=None,
        score=score,
    )


def _names(results: list[RetrievedChunk]) -> list[str]:
    return [hit.content for hit in results]


def test_rrf_fused_order():
    dense = [_hit("a"), _hit("b"), _hit("c")]
    keyword = [_hit("c"), _hit("d"), _hit("a")]

    fused = reciprocal_rank_fusion([dense, keyword])

    # a: 1/61 + 1/63 · c: 1/63 + 1/61 (tie → a, seen first) · b: 1/62 · d: 1/62 (tie → b)
    assert _names(fused) == ["a", "c", "b", "d"]
    assert fused[0].score == round(1 / 61 + 1 / 63, 6)
    assert fused[2].score == round(1 / 62, 6)


def test_rrf_found_by_both_beats_first_in_one():
    dense = [_hit("only-dense"), _hit("both")]
    keyword = [_hit("only-keyword"), _hit("both")]

    # both: 2 × 1/62 ≈ 0.0323 > first in a single list: 1/61 ≈ 0.0164
    assert _names(reciprocal_rank_fusion([dense, keyword]))[0] == "both"


def test_rrf_ignores_the_original_scores():
    # Keyword IDF scores (10+) would swamp cosine scores (≤1) if they were added up
    dense = [_hit("x", score=0.9), _hit("y", score=0.8)]
    keyword = [_hit("y", score=12.0), _hit("x", score=11.0)]

    fused = reciprocal_rank_fusion([dense, keyword])

    assert fused[0].score == fused[1].score  # same ranks, mirrored → same RRF score


def test_rrf_each_chunk_once_and_top_k():
    fused = reciprocal_rank_fusion([[_hit("a"), _hit("b")], [_hit("b"), _hit("a")]], top_k=1)

    assert len(fused) == 1


def test_rrf_empty_lists():
    assert reciprocal_rank_fusion([[], []]) == []
    assert _names(reciprocal_rank_fusion([[], [_hit("a")]])) == ["a"]


# ---------- hybrid search against the database ----------


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


def _between(a: int, b: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[a] = vector[b] = 0.5**0.5  # unit length, halfway between two axes
    return vector


class FakeEmbedder:
    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self.vectors = vectors
        self.calls = 0

    async def aembed_query(self, query: str) -> list[float]:
        self.calls += 1
        return self.vectors[query]


# Axis 0 = "refunds", axis 1 = "XR-9000 hardware", axis 2 = unrelated
CHUNKS = [
    # Worded differently from the question: only dense finds it
    ("You can get your money back within 30 days.", _axis(0)),
    # Has the exact code but a weak embedding: only keyword finds it
    ("Firmware 2.1 for the XR-9000 fixes charging.", _axis(2)),
    # Close in meaning AND has the code: both find it
    ("Refund rules for the XR-9000: 30 days.", _between(0, 1)),
    ("Our office is closed on Sundays.", _axis(2)),
]
QUESTION = "XR-9000 refund"
EMBEDDER = FakeEmbedder({QUESTION: _axis(0), "office": _axis(2)})


def _org_id(client, auth_headers, email: str = "alice@test.com") -> uuid.UUID:
    return uuid.UUID(client.get("/api/v1/orgs", headers=auth_headers(email)).json()[0]["id"])


def _add_document(run_in_db, org_id: uuid.UUID, chunks, *, status=DocumentStatus.READY) -> None:
    async def work(db):
        document = Document(
            organization_id=org_id,
            title="Product Handbook",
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
                    token_count=len(content) // 4,
                    embedding=vector,
                )
            )
        await db.commit()

    run_in_db(work)


def _search(run_in_db, org_id: uuid.UUID, query: str, embedder=EMBEDDER, top_k: int = 8):
    async def work(db):
        return await hybrid_search(db, org_id, query, top_k=top_k, embedder=embedder)

    return run_in_db(work)


def test_hybrid_finds_what_each_search_alone_misses(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_document(run_in_db, org, CHUNKS)

    contents = _names(_search(run_in_db, org, QUESTION, top_k=3))

    assert contents[0] == "Refund rules for the XR-9000: 30 days."  # found by both
    assert "You can get your money back within 30 days." in contents  # dense only
    assert "Firmware 2.1 for the XR-9000 fixes charging." in contents  # keyword's 2nd
    assert "Our office is closed on Sundays." not in contents  # neither search likes it


def test_hybrid_top_k(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_document(run_in_db, org, CHUNKS)

    assert len(_search(run_in_db, org, QUESTION, top_k=2)) == 2


def test_hybrid_only_the_organizations_own_chunks(client, auth_headers, run_in_db):
    alice = _org_id(client, auth_headers, "alice@test.com")
    bob = _org_id(client, auth_headers, "bob@test.com")
    _add_document(run_in_db, bob, CHUNKS)

    assert _search(run_in_db, alice, QUESTION) == []


def test_hybrid_ignores_documents_that_are_not_ready(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_document(run_in_db, org, CHUNKS, status=DocumentStatus.PROCESSING)

    assert _search(run_in_db, org, QUESTION) == []


def test_hybrid_blank_query_returns_nothing_without_embedding(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    embedder = FakeEmbedder({})

    assert _search(run_in_db, org, "   ", embedder) == []
    assert embedder.calls == 0


def test_search_endpoint_hybrid_mode(client, auth_headers, run_in_db, monkeypatch):
    headers = auth_headers("alice@test.com")
    org = _org_id(client, auth_headers)
    _add_document(run_in_db, org, CHUNKS)
    monkeypatch.setattr("app.retrieval.hybrid.get_embedding_service", lambda: EMBEDDER)

    response = client.post(
        SEARCH,
        headers={**headers, "X-Organization-Id": str(org)},
        json={"query": QUESTION, "mode": "hybrid", "top_k": 3},
    )

    assert response.status_code == 200
    results = response.json()
    assert len(results) == 3
    assert results[0]["content"] == "Refund rules for the XR-9000: 30 days."
