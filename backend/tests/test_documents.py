import asyncio

import pytest
from botocore.exceptions import BotoCoreError, ClientError

from app.services.storage_service import StorageService

DOCS = "/api/v1/documents"
PDF_BYTES = b"%PDF-1.4\n%%EOF"


@pytest.fixture
def docs_storage(monkeypatch) -> StorageService:
    """Point the document service at a TEST bucket (skip if storage isn't running)."""
    service = StorageService(bucket="test-documents")
    try:
        asyncio.run(service.ensure_bucket())
    except (BotoCoreError, ClientError):
        pytest.skip("Object storage not running (docker compose up -d storage)")
    monkeypatch.setattr("app.services.document_service.storage", service)
    return service


def _with_first_org(client, headers):
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


def _upload(client, headers, filename="Return Policy.pdf", data=PDF_BYTES, title=None):
    form = {"title": title} if title else None
    return client.post(
        f"{DOCS}/upload", headers=headers, files={"file": (filename, data)}, data=form
    )


def test_upload_list_get(client, auth_headers, docs_storage):
    alice = _with_first_org(client, auth_headers("alice@test.com"))

    response = _upload(client, alice)

    assert response.status_code == 201
    doc = response.json()
    assert doc["title"] == "Return Policy"
    assert doc["status"] == "pending"
    assert doc["source_type"] == "pdf"
    assert doc["size_bytes"] == len(PDF_BYTES)
    assert "storage_key" not in doc  # internal detail, never exposed

    assert [d["id"] for d in client.get(DOCS, headers=alice).json()] == [doc["id"]]
    assert client.get(f"{DOCS}/{doc['id']}", headers=alice).status_code == 200


def test_file_is_really_stored_then_deleted(client, auth_headers, docs_storage):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    doc_id = _upload(client, alice).json()["id"]
    org_id = alice["X-Organization-Id"]
    key = f"{org_id}/{doc_id}/Return_Policy.pdf"

    assert asyncio.run(docs_storage.download(key)) == PDF_BYTES

    assert client.delete(f"{DOCS}/{doc_id}", headers=alice).status_code == 204
    assert client.get(f"{DOCS}/{doc_id}", headers=alice).status_code == 404
    with pytest.raises(FileNotFoundError):
        asyncio.run(docs_storage.download(key))


def test_other_tenant_cannot_see_or_delete(client, auth_headers, docs_storage):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    bob = _with_first_org(client, auth_headers("bob@test.com"))
    doc_id = _upload(client, alice).json()["id"]

    assert client.get(DOCS, headers=bob).json() == []
    assert client.get(f"{DOCS}/{doc_id}", headers=bob).status_code == 404
    assert client.delete(f"{DOCS}/{doc_id}", headers=bob).status_code == 404
    assert client.get(f"{DOCS}/{doc_id}", headers=alice).status_code == 200  # still there


def test_rejected_uploads(client, auth_headers, docs_storage):
    alice = _with_first_org(client, auth_headers("alice@test.com"))

    assert _upload(client, alice, "virus.exe", b"MZ").status_code == 415
    assert _upload(client, alice, "fake.pdf", b"MZ not a pdf").status_code == 400
    assert _upload(client, alice, "empty.txt", b"").status_code == 400
    big = b"a" * (10 * 1024 * 1024 + 1)
    assert _upload(client, alice, "big.txt", big).status_code == 413
    assert client.get(DOCS, headers=alice).json() == []  # nothing was saved
