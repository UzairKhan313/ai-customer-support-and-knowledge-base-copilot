import uuid

from app.models.document import Document, DocumentSourceType, DocumentStatus

DOCS = "/api/v1/documents"
HASH = "a" * 64


def _with_first_org(client, headers):
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


def _create(run_in_db, org_id: str, **fields) -> uuid.UUID:
    """One document per call (= per transaction), so created_at differs between them."""

    async def work(db):
        document = Document(
            organization_id=uuid.UUID(org_id),
            title="Return Policy",
            source_type=DocumentSourceType.TXT,
            **fields,
        )
        db.add(document)
        await db.commit()
        return document.id

    return run_in_db(work)


def _get(run_in_db, document_id: uuid.UUID) -> Document | None:
    async def work(db):
        return await db.get(Document, document_id)

    return run_in_db(work)


def _original_with_duplicates(run_in_db, org_id: str, count: int):
    original = _create(
        run_in_db, org_id, status=DocumentStatus.READY, content_hash=HASH, chunk_count=3
    )
    duplicates = [
        _create(
            run_in_db,
            org_id,
            status=DocumentStatus.DUPLICATE,
            content_hash=HASH,
            duplicate_of_id=original,
        )
        for _ in range(count)
    ]
    return original, duplicates


def test_deleting_original_promotes_oldest_duplicate(client, auth_headers, run_in_db, queued_jobs):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    original, (oldest, newer) = _original_with_duplicates(run_in_db, alice["X-Organization-Id"], 2)

    assert client.delete(f"{DOCS}/{original}", headers=alice).status_code == 204

    assert _get(run_in_db, original) is None
    successor = _get(run_in_db, oldest)
    assert successor.status == DocumentStatus.PENDING
    assert successor.duplicate_of_id is None
    assert successor.content_hash is None  # recomputed by the worker
    assert queued_jobs == [("ingest_document_task", str(oldest))]
    # The other duplicate now points to the document that took over
    other = _get(run_in_db, newer)
    assert other.status == DocumentStatus.DUPLICATE
    assert other.duplicate_of_id == oldest


def test_deleting_document_without_duplicates_queues_nothing(
    client, auth_headers, run_in_db, queued_jobs
):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    document_id = _create(run_in_db, alice["X-Organization-Id"], status=DocumentStatus.READY)

    assert client.delete(f"{DOCS}/{document_id}", headers=alice).status_code == 204
    assert queued_jobs == []


def test_deleting_a_duplicate_promotes_nothing(client, auth_headers, run_in_db, queued_jobs):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    original, (duplicate,) = _original_with_duplicates(run_in_db, alice["X-Organization-Id"], 1)

    assert client.delete(f"{DOCS}/{duplicate}", headers=alice).status_code == 204

    assert _get(run_in_db, original).status == DocumentStatus.READY
    assert queued_jobs == []


def test_orphaned_duplicate_can_be_retried(client, auth_headers, run_in_db, queued_jobs):
    # Duplicates whose original was deleted before promotion existed
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    orphan = _create(
        run_in_db,
        alice["X-Organization-Id"],
        status=DocumentStatus.DUPLICATE,
        content_hash=HASH,
        duplicate_of_id=None,
    )

    response = client.post(f"{DOCS}/{orphan}/retry", headers=alice)

    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert queued_jobs == [("ingest_document_task", str(orphan))]


def test_duplicate_with_existing_original_cannot_be_retried(
    client, auth_headers, run_in_db, queued_jobs
):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    _, (duplicate,) = _original_with_duplicates(run_in_db, alice["X-Organization-Id"], 1)

    assert client.post(f"{DOCS}/{duplicate}/retry", headers=alice).status_code == 409
    assert queued_jobs == []
