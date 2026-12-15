import uuid

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError, StatementError

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.services.embeddings import EMBEDDING_DIMENSIONS


def _org_id(client, auth_headers, email: str) -> uuid.UUID:
    headers = auth_headers(email)
    return uuid.UUID(client.get("/api/v1/orgs", headers=headers).json()[0]["id"])


def _vector(position: int) -> list[float]:
    """A unit vector pointing along one axis — easy to reason about distances."""
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


def _chunk(document: Document, index: int, content: str, **extra) -> DocumentChunk:
    return DocumentChunk(
        organization_id=document.organization_id,
        document_id=document.id,
        chunk_index=index,
        content=content,
        token_count=len(content) // 4,
        embedding=extra.pop("embedding", _vector(index)),
        **extra,
    )


async def _add_document(db, org_id: uuid.UUID) -> Document:
    document = Document(
        organization_id=org_id,
        title="Return Policy",
        source_type=DocumentSourceType.TXT,
        status=DocumentStatus.PROCESSING,
    )
    db.add(document)
    await db.flush()
    return document


def test_search_vector_is_filled_by_postgres(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers, "alice@test.com")

    async def work(db):
        document = await _add_document(db, org)
        db.add(_chunk(document, 0, "Customers can get a refund within 30 days.", heading="Returns"))
        await db.commit()

        def matches(words: str):
            return select(func.count()).where(
                DocumentChunk.search_vector.op("@@")(func.plainto_tsquery("english", words))
            )

        return (
            await db.scalar(matches("refunds")),  # stemming: refunds → refund
            await db.scalar(matches("returns")),  # the heading is searchable too
            await db.scalar(matches("shipping")),
        )

    assert run_in_db(work) == (1, 1, 0)


def test_nearest_chunk_by_cosine_distance(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers, "alice@test.com")

    async def work(db):
        document = await _add_document(db, org)
        db.add_all([_chunk(document, i, f"chunk {i}") for i in range(3)])
        await db.commit()

        query = _vector(2)
        rows = await db.execute(
            select(DocumentChunk.chunk_index)
            .order_by(DocumentChunk.embedding.cosine_distance(query))
            .limit(1)
        )
        return rows.scalar_one()

    assert run_in_db(work) == 2


def test_embedding_round_trips(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers, "alice@test.com")

    async def work(db):
        document = await _add_document(db, org)
        db.add(_chunk(document, 0, "hello", embedding=_vector(5)))
        await db.commit()
        return await db.scalar(select(DocumentChunk.embedding))

    stored = run_in_db(work)
    assert len(stored) == EMBEDDING_DIMENSIONS
    assert stored[5] == 1.0


def test_wrong_dimension_is_rejected(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers, "alice@test.com")

    async def work(db):
        document = await _add_document(db, org)
        db.add(_chunk(document, 0, "hello", embedding=[0.1, 0.2, 0.3]))
        await db.commit()

    with pytest.raises(StatementError):
        run_in_db(work)


def test_chunk_index_is_unique_per_document(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers, "alice@test.com")

    async def work(db):
        document = await _add_document(db, org)
        db.add_all([_chunk(document, 0, "first"), _chunk(document, 0, "again")])
        await db.commit()

    with pytest.raises(IntegrityError):
        run_in_db(work)


def test_deleting_document_deletes_its_chunks(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers, "alice@test.com")

    async def work(db):
        document = await _add_document(db, org)
        db.add_all([_chunk(document, i, f"chunk {i}") for i in range(3)])
        await db.commit()

        await db.execute(delete(Document).where(Document.id == document.id))
        await db.commit()
        return await db.scalar(select(func.count()).select_from(DocumentChunk))

    assert run_in_db(work) == 0


def test_search_indexes_exist(client, run_in_db):
    async def work(db):
        rows = await db.execute(
            text("SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'chunks'")
        )
        return dict(rows.all())

    indexes = run_in_db(work)
    assert "USING hnsw (embedding vector_cosine_ops)" in indexes["ix_chunks_embedding_hnsw"]
    assert "USING gin (search_vector)" in indexes["ix_chunks_search_vector"]
