"""M62: replacing a file and re-checking web pages, without a moment of stale or missing answers."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.config import settings
from app.core.queue import QueueUnavailableError
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.retrieval.keyword import keyword_search
from app.services import document_service, document_update_service, ingestion_service
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.parsers import ParsedPage, ParseError
from app.services.parsers.web_parser import ParsedWebPage
from app.workers import tasks
from app.workers.main import WorkerSettings
from tests.conftest import TestSession

DOCS = "/api/v1/documents"
OLD = b"Returns are accepted within thirty days of purchase."
NEW = b"Returns are accepted within fourteen days of purchase."


class FakeStorage:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    async def upload(self, key: str, data: bytes, content_type: str) -> None:
        self.files[key] = data

    async def download(self, key: str) -> bytes:
        if key not in self.files:
            raise FileNotFoundError(key)
        return self.files[key]

    async def delete(self, key: str) -> None:
        self.files.pop(key, None)


class FakeEmbedder:
    """Optionally runs something in the middle of an update, to test what happens meanwhile."""

    def __init__(self, meanwhile=None) -> None:
        self.calls = 0
        self.meanwhile = meanwhile

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        if self.meanwhile:
            await self.meanwhile()
        return [[1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1) for _ in texts]


@pytest.fixture
def files(monkeypatch) -> dict[str, bytes]:
    fake = FakeStorage()
    for module in (ingestion_service, document_service, document_update_service):
        monkeypatch.setattr(module, "storage", fake)
    return fake.files


@pytest.fixture
def website(monkeypatch) -> dict:
    """What the web page says right now. An exception as "text" = the fetch fails."""
    site = {"text": OLD.decode()}

    async def fake_fetch(url: str) -> ParsedWebPage:
        if isinstance(site["text"], Exception):
            raise site["text"]
        return ParsedWebPage(url, "Returns", [ParsedPage(page_number=1, text=site["text"])])

    monkeypatch.setattr(ingestion_service, "fetch_and_parse_url", fake_fetch)
    monkeypatch.setattr(document_update_service, "fetch_and_parse_url", fake_fetch)
    return site


@pytest.fixture
def alice(client, auth_headers) -> dict[str, str]:
    headers = auth_headers("alice@test.com")
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


def _ingest(run_in_db, document_id: str):
    return run_in_db(
        lambda db: ingestion_service.ingest_document(db, uuid.UUID(document_id), FakeEmbedder())
    )


def _update(run_in_db, document_id: str, embedder=None) -> str:
    return run_in_db(
        lambda db: document_update_service.update_document(
            db, uuid.UUID(document_id), embedder or FakeEmbedder()
        )
    )


def _upload(client, alice, run_in_db, data=OLD, name="policy.txt") -> str:
    document_id = client.post(f"{DOCS}/upload", headers=alice, files={"file": (name, data)}).json()[
        "id"
    ]
    _ingest(run_in_db, document_id)
    return document_id


def _replace(client, alice, document_id, data=NEW, name="policy.txt"):
    return client.post(f"{DOCS}/{document_id}/replace", headers=alice, files={"file": (name, data)})


def _add_page(run_in_db, alice) -> str:
    async def work(db):
        document = Document(
            organization_id=uuid.UUID(alice["X-Organization-Id"]),
            title="Returns",
            source_type=DocumentSourceType.URL,
            source_url="https://example.com/returns",
            status=DocumentStatus.PENDING,
        )
        db.add(document)
        await db.commit()
        return str(document.id)

    document_id = run_in_db(work)
    _ingest(run_in_db, document_id)
    return document_id


def _get(client, alice, document_id) -> dict:
    return client.get(f"{DOCS}/{document_id}", headers=alice).json()


def _set(run_in_db, document_id, **values) -> None:
    async def work(db):
        await db.execute(
            update(Document).where(Document.id == uuid.UUID(document_id)).values(**values)
        )
        await db.commit()

    run_in_db(work)


def _found(run_in_db, alice, word: str) -> list[str]:
    """What the assistant's search finds."""
    org = uuid.UUID(alice["X-Organization-Id"])
    return [c.content for c in run_in_db(lambda db: keyword_search(db, org, word))]


# ---------- Replacing a file ----------


def test_replace_swaps_the_content_and_keeps_the_document(
    client, alice, run_in_db, files, queued_jobs
):
    document_id = _upload(client, alice, run_in_db)

    response = _replace(client, alice, document_id, name="policy-2027.txt")

    assert response.status_code == 202
    assert response.json()["is_updating"] is True
    assert queued_jobs[-1] == ("update_document_task", document_id)
    # Not processed yet: still ready, and the old version still answers
    assert response.json()["status"] == "ready"
    assert _found(run_in_db, alice, "thirty")

    assert _update(run_in_db, document_id) == "updated"

    document = _get(client, alice, document_id)
    assert document["id"] == document_id
    assert document["title"] == "policy"
    assert document["filename"] == "policy-2027.txt"
    assert document["size_bytes"] == len(NEW)
    assert document["is_updating"] is False
    assert document["content_updated_at"] is not None
    assert _found(run_in_db, alice, "fourteen")
    assert not _found(run_in_db, alice, "thirty")
    assert list(files.values()) == [NEW]  # the old file is gone


def test_failed_replacement_keeps_the_old_version(client, alice, run_in_db, files):
    document_id = _upload(client, alice, run_in_db)
    _replace(client, alice, document_id, b"%PDF-1.4 broken", "policy.pdf")

    assert _update(run_in_db, document_id) == "failed"

    document = _get(client, alice, document_id)
    assert document["status"] == "ready"
    assert document["source_type"] == "txt"
    assert document["update_error"]
    assert document["is_updating"] is False
    assert _found(run_in_db, alice, "thirty")
    assert list(files.values()) == [OLD]


def test_newest_replacement_wins(client, alice, run_in_db, files):
    """A second upload while the first is being processed: the first must not be saved."""
    document_id = _upload(client, alice, run_in_db)
    _replace(client, alice, document_id, b"Returns within seven days.")

    async def upload_again():
        await asyncio.to_thread(_replace, client, alice, document_id)

    assert _update(run_in_db, document_id, FakeEmbedder(meanwhile=upload_again)) == "skipped"
    assert _found(run_in_db, alice, "thirty")

    assert _update(run_in_db, document_id) == "updated"
    assert _found(run_in_db, alice, "fourteen")
    assert not _found(run_in_db, alice, "seven")
    assert list(files.values()) == [NEW]
    assert _update(run_in_db, document_id) == "skipped"  # a leftover job does nothing


def test_deleted_while_updating(client, alice, run_in_db, files):
    document_id = _upload(client, alice, run_in_db)
    _replace(client, alice, document_id)

    async def delete_it():
        await asyncio.to_thread(client.delete, f"{DOCS}/{document_id}", headers=alice)

    assert _update(run_in_db, document_id, FakeEmbedder(meanwhile=delete_it)) == "skipped"
    assert files == {}


def test_replacement_equal_to_another_document_is_refused(client, alice, run_in_db, files):
    document_id = _upload(client, alice, run_in_db)
    _upload(client, alice, run_in_db, NEW, "Other policy.txt")
    _replace(client, alice, document_id)

    assert _update(run_in_db, document_id) == "failed"
    assert "Other policy" in _get(client, alice, document_id)["update_error"]


def test_old_copies_do_not_bring_the_old_policy_back(client, alice, run_in_db, files, queued_jobs):
    document_id = _upload(client, alice, run_in_db)
    copy_id = _upload(client, alice, run_in_db, name="copy.txt")
    assert _get(client, alice, copy_id)["status"] == "duplicate"
    _replace(client, alice, document_id)

    assert _update(run_in_db, document_id) == "updated"

    copy = _get(client, alice, copy_id)
    assert (copy["status"], copy["duplicate_of_id"]) == ("duplicate", None)
    assert not _found(run_in_db, alice, "thirty")


def test_replace_is_refused(client, alice, auth_headers, run_in_db, files, website):
    document_id = _upload(client, alice, run_in_db)
    assert _replace(client, alice, document_id, b"MZ", "virus.exe").status_code == 415
    assert _replace(client, alice, document_id, b"", "empty.txt").status_code == 400

    website["text"] = "Another page"
    page_id = _add_page(run_in_db, alice)
    assert _replace(client, alice, page_id).status_code == 409  # a web page
    _set(run_in_db, document_id, status=DocumentStatus.PROCESSING)
    assert _replace(client, alice, document_id).status_code == 409  # not ready

    bob = auth_headers("bob@test.com")
    bob["X-Organization-Id"] = client.get("/api/v1/orgs", headers=bob).json()[0]["id"]
    assert _replace(client, bob, document_id).status_code == 404
    assert client.post(f"{DOCS}/{page_id}/refresh", headers=bob).status_code == 404
    assert list(files.values()) == [OLD]


def test_queue_down_undoes_the_request(client, alice, run_in_db, files, monkeypatch):
    document_id = _upload(client, alice, run_in_db)

    async def no_queue(*args):
        raise QueueUnavailableError

    monkeypatch.setattr("app.api.v1.documents.enqueue", no_queue)
    assert _replace(client, alice, document_id).status_code == 503
    assert _get(client, alice, document_id)["is_updating"] is False
    assert list(files.values()) == [OLD]


# ---------- Re-checking web pages ----------


def test_refresh_changed_page(client, alice, run_in_db, website, queued_jobs):
    page_id = _add_page(run_in_db, alice)
    website["text"] = NEW.decode()

    assert client.post(f"{DOCS}/{page_id}/refresh", headers=alice).status_code == 202
    assert queued_jobs == [("update_document_task", page_id)]
    assert _update(run_in_db, page_id) == "updated"

    assert _found(run_in_db, alice, "fourteen")
    assert not _found(run_in_db, alice, "thirty")
    assert _get(client, alice, page_id)["last_checked_at"] is not None


def test_unchanged_page_is_not_embedded_again(client, alice, run_in_db, website):
    page_id = _add_page(run_in_db, alice)
    client.post(f"{DOCS}/{page_id}/refresh", headers=alice)
    embedder = FakeEmbedder()

    assert _update(run_in_db, page_id, embedder) == "unchanged"

    assert embedder.calls == 0
    page = _get(client, alice, page_id)
    assert page["last_checked_at"] is not None
    assert page["content_updated_at"] is None
    assert _found(run_in_db, alice, "thirty")


def test_unreachable_page_keeps_the_old_version(client, alice, run_in_db, website):
    page_id = _add_page(run_in_db, alice)
    website["text"] = ParseError("The website could not be reached")
    client.post(f"{DOCS}/{page_id}/refresh", headers=alice)

    assert _update(run_in_db, page_id) == "failed"

    page = _get(client, alice, page_id)
    assert page["status"] == "ready"
    assert page["update_error"] == "The website could not be reached"
    assert page["last_checked_at"] is not None  # waits for the next interval
    assert _found(run_in_db, alice, "thirty")


def test_files_cannot_be_refreshed(client, alice, run_in_db, files):
    document_id = _upload(client, alice, run_in_db)
    assert client.post(f"{DOCS}/{document_id}/refresh", headers=alice).status_code == 409


# ---------- The scheduled sweep ----------


def _claim(run_in_db) -> list[str]:
    return [str(i) for i in run_in_db(document_update_service.claim_due_pages)]


def test_only_due_pages_are_claimed_once(client, alice, run_in_db, website, files, monkeypatch):
    now = datetime.now(UTC)
    due = _add_page(run_in_db, alice)
    website["text"] = "Shipping takes two days."
    never_checked = _add_page(run_in_db, alice)
    website["text"] = "We are open on Mondays."
    fresh = _add_page(run_in_db, alice)
    old_file = _upload(client, alice, run_in_db, b"An old file")
    long_ago = now - timedelta(hours=settings.url_refresh_hours + 1)
    _set(run_in_db, due, last_checked_at=long_ago - timedelta(hours=1))
    _set(run_in_db, never_checked, created_at=long_ago)
    _set(run_in_db, fresh, created_at=long_ago, last_checked_at=now)
    _set(run_in_db, old_file, created_at=long_ago)

    with monkeypatch.context() as patch:
        patch.setattr(settings, "url_refresh_hours", 0)
        assert _claim(run_in_db) == []  # switched off

    assert _claim(run_in_db) == [due, never_checked]
    assert _claim(run_in_db) == []  # already on their way


def test_lost_updates_are_reported(client, alice, run_in_db, files):
    document_id = _upload(client, alice, run_in_db)
    _replace(client, alice, document_id)
    _set(run_in_db, document_id, update_started_at=datetime.now(UTC) - timedelta(hours=2))
    assert _get(client, alice, document_id)["is_updating"] is False  # the UI stops waiting

    assert run_in_db(document_update_service.fail_lost_updates) == 1

    assert "didn't finish" in _get(client, alice, document_id)["update_error"]
    assert list(files.values()) == [OLD]


def test_sweep_task_queues_the_update_task(client, alice, run_in_db, website, monkeypatch):
    page_id = _add_page(run_in_db, alice)
    _set(run_in_db, page_id, created_at=datetime.now(UTC) - timedelta(days=30))
    website["text"] = NEW.decode()
    monkeypatch.setattr(tasks, "AsyncSessionLocal", TestSession)
    monkeypatch.setattr(ingestion_service, "get_embedding_service", FakeEmbedder)
    jobs = []

    class FakeRedis:
        async def enqueue_job(self, name, *args):
            jobs.append((name, *args))

    result = asyncio.run(tasks.refresh_due_pages_task({"redis": FakeRedis()}))
    assert result == "1 queued"
    assert jobs == [("update_document_task", page_id)]
    assert asyncio.run(tasks.update_document_task({"job_try": 1}, page_id)) == "updated"

    async def count(db):
        return len(list(await db.scalars(select(DocumentChunk))))

    assert run_in_db(count) == 1


def test_tasks_are_registered():
    assert tasks.update_document_task in WorkerSettings.functions
    assert [job.coroutine for job in WorkerSettings.cron_jobs] == [tasks.refresh_due_pages_task]
