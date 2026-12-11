import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.services import document_service

HASH = "a" * 64


def _org_id(client, auth_headers, email: str) -> uuid.UUID:
    headers = auth_headers(email)
    return uuid.UUID(client.get("/api/v1/orgs", headers=headers).json()[0]["id"])


def _document(org_id: uuid.UUID, title: str = "Return Policy") -> Document:
    return Document(
        organization_id=org_id,
        title=title,
        source_type=DocumentSourceType.TXT,
        status=DocumentStatus.PROCESSING,
    )


def test_second_identical_document_is_marked_duplicate(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers, "alice@test.com")

    async def work(db):
        first, second = _document(org), _document(org, "Return Policy (copy)")
        db.add_all([first, second])
        await db.flush()

        assert await document_service.apply_content_hash(db, first, HASH) is None
        original = await document_service.apply_content_hash(db, second, HASH)
        await db.commit()
        return first.id, original.id, second.status, second.duplicate_of_id

    first_id, original_id, status, duplicate_of = run_in_db(work)
    assert original_id == first_id
    assert status == DocumentStatus.DUPLICATE
    assert duplicate_of == first_id


def test_failed_original_does_not_block_reupload(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers, "alice@test.com")

    async def work(db):
        failed, retry = _document(org), _document(org)
        failed.status = DocumentStatus.FAILED
        failed.content_hash = HASH
        db.add_all([failed, retry])
        await db.flush()
        original = await document_service.apply_content_hash(db, retry, HASH)
        await db.commit()
        return original, retry.status

    original, status = run_in_db(work)
    assert original is None
    assert status == DocumentStatus.PROCESSING  # treated as a new original


def test_same_content_in_another_org_is_not_a_duplicate(client, auth_headers, run_in_db):
    alice_org = _org_id(client, auth_headers, "alice@test.com")
    bob_org = _org_id(client, auth_headers, "bob@test.com")

    async def work(db):
        alices, bobs = _document(alice_org), _document(bob_org)
        db.add_all([alices, bobs])
        await db.flush()
        await document_service.apply_content_hash(db, alices, HASH)
        original = await document_service.apply_content_hash(db, bobs, HASH)
        await db.commit()
        return original

    assert run_in_db(work) is None  # each company keeps its own copy


def test_database_blocks_two_active_originals(client, auth_headers, run_in_db):
    """The race-condition safety net: even if the code check is skipped, the index refuses."""
    org = _org_id(client, auth_headers, "alice@test.com")

    async def work(db):
        first, second = _document(org), _document(org)
        first.content_hash = HASH
        second.content_hash = HASH  # both "active" with the same content
        db.add_all([first, second])
        with pytest.raises(IntegrityError):
            await db.commit()

    run_in_db(work)
