import asyncio
import uuid

import pytest
from arq import Retry
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.services import ingestion_service, url_safety
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.parsers import ParsedPage
from app.services.parsers.web_parser import ParsedWebPage
from app.workers.main import WorkerSettings
from app.workers.tasks import ingest_document_task

DOCS = "/api/v1/documents"
# Long enough to produce several chunks
POLICY = "Returns\n\n" + "You can return any item within 30 days for a full refund. " * 60


class FakeStorage:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    async def download(self, key: str) -> bytes:
        if key not in self.files:
            raise FileNotFoundError(key)
        return self.files[key]


class FakeEmbedder:
    """Same vector for every text: we test the pipeline here, not the model (that's M27)."""

    def __init__(self) -> None:
        self.calls = 0

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        return [[1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1) for _ in texts]


class BrokenEmbedder:
    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("model crashed")


@pytest.fixture
def files(monkeypatch) -> FakeStorage:
    fake = FakeStorage()
    monkeypatch.setattr(ingestion_service, "storage", fake)
    return fake


def _org_id(client, auth_headers, email: str = "alice@test.com") -> uuid.UUID:
    headers = auth_headers(email)
    return uuid.UUID(client.get("/api/v1/orgs", headers=headers).json()[0]["id"])


def _create(run_in_db, org_id: uuid.UUID, **fields) -> uuid.UUID:
    values = {
        "title": "Return Policy",
        "source_type": DocumentSourceType.TXT,
        "storage_key": "policy.txt",
        "status": DocumentStatus.PENDING,
        **fields,
    }

    async def work(db):
        document = Document(organization_id=org_id, **values)
        db.add(document)
        await db.commit()
        return document.id

    return run_in_db(work)


def _ingest(run_in_db, document_id: uuid.UUID, embedder=None):
    async def work(db):
        return await ingestion_service.ingest_document(db, document_id, embedder or FakeEmbedder())

    return run_in_db(work)


def _load(run_in_db, document_id: uuid.UUID) -> tuple[Document, list[DocumentChunk]]:
    async def work(db):
        document = await db.get(Document, document_id)
        chunks = await db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
        return document, list(chunks)

    return run_in_db(work)


# ---------- The pipeline ----------


def test_text_file_becomes_ready_with_chunks(client, auth_headers, run_in_db, files):
    org = _org_id(client, auth_headers)
    files.files["policy.txt"] = POLICY.encode()
    document_id = _create(run_in_db, org)

    assert _ingest(run_in_db, document_id) == DocumentStatus.READY

    document, chunks = _load(run_in_db, document_id)
    assert document.status == DocumentStatus.READY
    assert document.error is None
    assert document.content_hash is not None
    assert len(chunks) > 1
    assert document.chunk_count == len(chunks)
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.organization_id == org for chunk in chunks)
    assert all(chunk.page_number == 1 and chunk.token_count > 0 for chunk in chunks)
    assert len(chunks[0].embedding) == EMBEDDING_DIMENSIONS


def test_identical_content_is_marked_duplicate(client, auth_headers, run_in_db, files):
    org = _org_id(client, auth_headers)
    files.files["a.txt"] = files.files["b.txt"] = POLICY.encode()
    first = _create(run_in_db, org, storage_key="a.txt")
    second = _create(run_in_db, org, storage_key="b.txt", title="Return Policy (copy)")

    assert _ingest(run_in_db, first) == DocumentStatus.READY
    assert _ingest(run_in_db, second) == DocumentStatus.DUPLICATE

    document, chunks = _load(run_in_db, second)
    assert document.duplicate_of_id == first
    assert chunks == []  # no wasted embeddings / duplicate search results


def test_unreadable_file_fails_with_a_message(client, auth_headers, run_in_db, files):
    org = _org_id(client, auth_headers)
    files.files["broken.pdf"] = b"%PDF-1.4 this is not really a PDF"
    document_id = _create(
        run_in_db, org, source_type=DocumentSourceType.PDF, storage_key="broken.pdf"
    )

    assert _ingest(run_in_db, document_id) == DocumentStatus.FAILED

    document, chunks = _load(run_in_db, document_id)
    assert document.error == "This PDF is damaged or can't be read"
    assert chunks == []


def test_missing_file_fails(client, auth_headers, run_in_db, files):
    org = _org_id(client, auth_headers)
    document_id = _create(run_in_db, org, storage_key="gone.txt")

    assert _ingest(run_in_db, document_id) == DocumentStatus.FAILED
    document, _ = _load(run_in_db, document_id)
    assert "missing" in document.error


def test_unexpected_error_fails_without_leaking_details(client, auth_headers, run_in_db, files):
    org = _org_id(client, auth_headers)
    files.files["policy.txt"] = POLICY.encode()
    document_id = _create(run_in_db, org)

    assert _ingest(run_in_db, document_id, BrokenEmbedder()) == DocumentStatus.FAILED

    document, chunks = _load(run_in_db, document_id)
    assert document.error == "Unexpected error while processing this document"
    assert document.content_hash is None  # rolled back with everything else
    assert chunks == []


def test_failed_document_can_be_processed_again(client, auth_headers, run_in_db, files):
    org = _org_id(client, auth_headers)
    document_id = _create(run_in_db, org)
    assert _ingest(run_in_db, document_id) == DocumentStatus.FAILED  # file not there yet

    files.files["policy.txt"] = POLICY.encode()
    assert _ingest(run_in_db, document_id) == DocumentStatus.READY
    document, _ = _load(run_in_db, document_id)
    assert document.error is None


def test_finished_document_is_not_processed_twice(client, auth_headers, run_in_db, files):
    org = _org_id(client, auth_headers)
    files.files["policy.txt"] = POLICY.encode()
    document_id = _create(run_in_db, org)
    _ingest(run_in_db, document_id)
    _, chunks_before = _load(run_in_db, document_id)

    embedder = FakeEmbedder()
    assert _ingest(run_in_db, document_id, embedder) == DocumentStatus.READY
    assert embedder.calls == 0  # skipped: no second embedding run
    _, chunks_after = _load(run_in_db, document_id)
    assert len(chunks_after) == len(chunks_before)


def test_web_page_uses_page_title_and_headings(client, auth_headers, run_in_db, monkeypatch):
    org = _org_id(client, auth_headers)

    async def fake_fetch(url: str) -> ParsedWebPage:
        return ParsedWebPage(
            url=url, title="Help Center", pages=[ParsedPage(1, POLICY, heading="Returns")]
        )

    monkeypatch.setattr(ingestion_service, "fetch_and_parse_url", fake_fetch)
    document_id = _create(
        run_in_db,
        org,
        source_type=DocumentSourceType.URL,
        source_url="https://example.com/help",
        title="example.com/help",  # the placeholder made from the URL
        storage_key=None,
    )

    assert _ingest(run_in_db, document_id) == DocumentStatus.READY
    document, chunks = _load(run_in_db, document_id)
    assert document.title == "Help Center"
    assert all(chunk.heading == "Returns" for chunk in chunks)


def test_deleted_document_is_ignored(client, run_in_db):
    assert _ingest(run_in_db, uuid.uuid4()) is None


# ---------- The worker task ----------


def test_ingest_task_is_registered():
    assert ingest_document_task in WorkerSettings.functions


def test_task_retries_when_same_content_is_saved_concurrently(monkeypatch):
    async def racing_ingest(db, document_id):
        raise IntegrityError("INSERT ...", {}, Exception("duplicate key"))

    monkeypatch.setattr(ingestion_service, "ingest_document", racing_ingest)
    with pytest.raises(Retry):
        asyncio.run(ingest_document_task({"job_try": 1}, str(uuid.uuid4())))


# ---------- The API ----------


def _with_first_org(client, headers):
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


def test_adding_a_url_queues_processing(client, auth_headers, queued_jobs, monkeypatch):
    async def fake_resolve(host):
        return ["93.184.216.34"]

    monkeypatch.setattr(url_safety, "resolve_host", fake_resolve)
    alice = _with_first_org(client, auth_headers("alice@test.com"))

    response = client.post(f"{DOCS}/url", headers=alice, json={"url": "https://example.com/faq"})

    assert response.status_code == 201
    assert queued_jobs == [("ingest_document_task", response.json()["id"])]


def test_retry_failed_document(client, auth_headers, run_in_db, queued_jobs):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    document_id = _create(
        run_in_db,
        uuid.UUID(alice["X-Organization-Id"]),
        status=DocumentStatus.FAILED,
        error="The website took too long to respond",
        content_hash="a" * 64,
    )

    response = client.post(f"{DOCS}/{document_id}/retry", headers=alice)

    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert response.json()["error"] is None
    assert queued_jobs == [("ingest_document_task", str(document_id))]
    document, _ = _load(run_in_db, document_id)
    assert document.content_hash is None


def test_cannot_retry_a_ready_document(client, auth_headers, run_in_db, queued_jobs):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    document_id = _create(
        run_in_db, uuid.UUID(alice["X-Organization-Id"]), status=DocumentStatus.READY
    )

    response = client.post(f"{DOCS}/{document_id}/retry", headers=alice)

    assert response.status_code == 409
    assert queued_jobs == []


def test_cannot_retry_another_tenants_document(client, auth_headers, run_in_db):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    bob_org = _org_id(client, auth_headers, "bob@test.com")
    document_id = _create(run_in_db, bob_org, status=DocumentStatus.FAILED)

    assert client.post(f"{DOCS}/{document_id}/retry", headers=alice).status_code == 404
