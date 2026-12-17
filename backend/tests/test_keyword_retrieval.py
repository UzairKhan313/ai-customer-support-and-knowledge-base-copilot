import uuid

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.retrieval.keyword import keyword_search, query_lexemes
from app.services.embeddings import EMBEDDING_DIMENSIONS

SEARCH = "/api/v1/search"

CATALOG = {
    "general-warranty": "Our warranty policy: every warranty covers defects. Warranty claims "
    "need a receipt. Extended warranty available. Warranty does not cover water damage.",
    "xr9000-spec": "Model XR-9000 specifications: 4K display, 2 year warranty, black box.",
    "shipping": "Standard shipping takes 3 to 5 business days. Express shipping is available.",
    "xr9000-recall": "Safety notice for XR-9000 owners: update the firmware before charging.",
    "returns": "Returns are accepted within 30 days with a receipt.",
}


def _org_id(client, auth_headers, email: str = "alice@test.com") -> uuid.UUID:
    return uuid.UUID(client.get("/api/v1/orgs", headers=auth_headers(email)).json()[0]["id"])


def _add_document(
    run_in_db,
    org_id: uuid.UUID,
    chunks: list[str],
    *,
    title: str = "Product Handbook",
    status: DocumentStatus = DocumentStatus.READY,
    heading: str | None = None,
) -> None:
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
        for index, content in enumerate(chunks):
            db.add(
                DocumentChunk(
                    organization_id=org_id,
                    document_id=document.id,
                    chunk_index=index,
                    content=content,
                    page_number=index + 1,
                    heading=heading,
                    token_count=len(content) // 4,
                    embedding=[0.0] * EMBEDDING_DIMENSIONS,  # not used by keyword search
                )
            )
        await db.commit()

    run_in_db(work)


def _search(run_in_db, org_id: uuid.UUID, query: str, top_k: int = 8):
    async def work(db):
        return await keyword_search(db, org_id, query, top_k=top_k)

    return run_in_db(work)


def _lexemes(run_in_db, query: str) -> list[str]:
    async def work(db):
        return await query_lexemes(db, query)

    return run_in_db(work)


def test_question_becomes_normalized_words(client, run_in_db):
    # Stop words dropped, words stemmed, product codes split like in the chunks
    assert sorted(_lexemes(run_in_db, "What is the warranty for model XR-9000?")) == [
        "-9000",
        "model",
        "warranti",
        "xr",
    ]
    assert _lexemes(run_in_db, "what is the") == []


def test_rare_exact_term_ranks_first(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_document(run_in_db, org, list(CATALOG.values()))

    results = _search(run_in_db, org, "What is the warranty for model XR-9000?")

    contents = [hit.content for hit in results]
    assert contents[0] == CATALOG["xr9000-spec"]  # rare words: model + XR-9000
    assert contents[1] == CATALOG["xr9000-recall"]  # XR-9000 only
    # Repeating a common word five times doesn't beat a rare product code
    assert contents.index(CATALOG["general-warranty"]) > contents.index(CATALOG["xr9000-recall"])
    assert CATALOG["shipping"] not in contents  # shares no word with the question
    assert [hit.score for hit in results] == sorted((hit.score for hit in results), reverse=True)


def test_any_word_is_enough(client, auth_headers, run_in_db):
    # "How long" isn't in the chunk: an AND query (plainto_tsquery) would find nothing
    org = _org_id(client, auth_headers)
    _add_document(run_in_db, org, ["The XR-9000 comes with a 24 month warranty."])

    assert len(_search(run_in_db, org, "How long is the warranty for the XR-9000?")) == 1


def test_stemming_matches_other_word_forms(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_document(run_in_db, org, ["Refunds are processed within 5 days."])

    assert len(_search(run_in_db, org, "how do I get refunded")) == 1  # refunded → refund


def test_heading_words_are_searchable(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_document(run_in_db, org, ["Contact us by email."], heading="Escalation procedure")

    assert len(_search(run_in_db, org, "escalation")) == 1


def test_only_the_organizations_own_chunks(client, auth_headers, run_in_db):
    alice = _org_id(client, auth_headers, "alice@test.com")
    bob = _org_id(client, auth_headers, "bob@test.com")
    _add_document(run_in_db, bob, ["Bob's internal XR-9000 pricing."], title="Bob Doc")

    assert _search(run_in_db, alice, "XR-9000 pricing") == []


def test_documents_that_are_not_ready_are_ignored(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_document(run_in_db, org, ["XR-9000 draft"], status=DocumentStatus.PROCESSING)

    assert _search(run_in_db, org, "XR-9000") == []


def test_stop_words_only_returns_nothing(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_document(run_in_db, org, list(CATALOG.values()))

    assert _search(run_in_db, org, "what is the") == []
    assert _search(run_in_db, org, "   ") == []


def test_top_k_and_citation_fields(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_document(run_in_db, org, list(CATALOG.values()), title="Product Handbook")

    results = _search(run_in_db, org, "XR-9000 warranty", top_k=2)

    assert len(results) == 2
    assert results[0].document_title == "Product Handbook"
    assert results[0].page_number == 2  # xr9000-spec is the 2nd chunk
    assert results[0].chunk_index == 1


def test_search_endpoint_keyword_mode(client, auth_headers, run_in_db):
    headers = auth_headers("alice@test.com")
    org = _org_id(client, auth_headers)
    _add_document(run_in_db, org, list(CATALOG.values()))

    response = client.post(
        SEARCH,
        headers={**headers, "X-Organization-Id": str(org)},
        json={"query": "XR-9000 firmware", "mode": "keyword", "top_k": 3},
    )

    assert response.status_code == 200
    assert response.json()[0]["content"] == CATALOG["xr9000-recall"]


def test_search_endpoint_rejects_unknown_mode(client, auth_headers):
    headers = auth_headers("alice@test.com")
    org = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]

    response = client.post(
        SEARCH,
        headers={**headers, "X-Organization-Id": org},
        json={"query": "x", "mode": "magic"},
    )

    assert response.status_code == 422
