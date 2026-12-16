import uuid

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.services.embeddings import EMBEDDING_DIMENSIONS

DOCS = "/api/v1/documents"


def _with_first_org(client, headers):
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


def _ready_document(run_in_db, org_id: str, chunk_count: int) -> uuid.UUID:
    async def work(db):
        document = Document(
            organization_id=uuid.UUID(org_id),
            title="Return Policy",
            source_type=DocumentSourceType.TXT,
            status=DocumentStatus.READY,
            chunk_count=chunk_count,
        )
        db.add(document)
        await db.flush()
        # Inserted in reverse order: the API must still return them in reading order
        for index in reversed(range(chunk_count)):
            db.add(
                DocumentChunk(
                    organization_id=document.organization_id,
                    document_id=document.id,
                    chunk_index=index,
                    content=f"Chunk number {index}",
                    page_number=1,
                    heading="Returns",
                    token_count=4,
                    embedding=[0.0] * EMBEDDING_DIMENSIONS,
                )
            )
        await db.commit()
        return document.id

    return run_in_db(work)


def test_list_chunks_in_reading_order(client, auth_headers, run_in_db):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    document_id = _ready_document(run_in_db, alice["X-Organization-Id"], 3)

    response = client.get(f"{DOCS}/{document_id}/chunks", headers=alice)

    assert response.status_code == 200
    chunks = response.json()
    assert [chunk["chunk_index"] for chunk in chunks] == [0, 1, 2]
    assert chunks[0]["content"] == "Chunk number 0"
    assert chunks[0]["heading"] == "Returns"
    assert "embedding" not in chunks[0]


def test_chunks_are_paginated(client, auth_headers, run_in_db):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    document_id = _ready_document(run_in_db, alice["X-Organization-Id"], 5)

    response = client.get(f"{DOCS}/{document_id}/chunks?limit=2&offset=2", headers=alice)

    assert [chunk["chunk_index"] for chunk in response.json()] == [2, 3]


def test_other_tenant_cannot_read_chunks(client, auth_headers, run_in_db):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    bob = _with_first_org(client, auth_headers("bob@test.com"))
    document_id = _ready_document(run_in_db, alice["X-Organization-Id"], 2)

    assert client.get(f"{DOCS}/{document_id}/chunks", headers=bob).status_code == 404
