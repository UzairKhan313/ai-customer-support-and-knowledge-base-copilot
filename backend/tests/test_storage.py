import asyncio
import uuid

import pytest
from botocore.exceptions import BotoCoreError, ClientError

from app.services.storage_service import StorageService, document_key, safe_filename

# ---------- Pure functions (no storage needed) ----------


def test_safe_filename_removes_folders():
    assert safe_filename("../../etc/passwd") == "passwd"
    assert safe_filename("C:\\Users\\me\\report.pdf") == "report.pdf"


def test_safe_filename_replaces_unsafe_characters():
    assert safe_filename("Return Policy (v2).pdf") == "Return_Policy_v2_.pdf"


def test_safe_filename_never_empty():
    assert safe_filename("...") == "file"


def test_document_key_is_tenant_first():
    org_id, doc_id = uuid.uuid4(), uuid.uuid4()
    assert document_key(org_id, doc_id, "faq.pdf") == f"{org_id}/{doc_id}/faq.pdf"


# ---------- Real storage (skipped if the container isn't running) ----------


@pytest.fixture
def test_storage() -> StorageService:
    service = StorageService(bucket="test-documents")  # never touches real uploads
    try:
        asyncio.run(service.ensure_bucket())
    except (BotoCoreError, ClientError):
        pytest.skip("Object storage not running (docker compose up -d storage)")
    return service


def test_upload_download_delete(test_storage: StorageService):
    key = f"tests/{uuid.uuid4()}/hello.txt"

    asyncio.run(test_storage.upload(key, b"hello world", "text/plain"))
    assert asyncio.run(test_storage.download(key)) == b"hello world"

    asyncio.run(test_storage.delete(key))
    with pytest.raises(FileNotFoundError):
        asyncio.run(test_storage.download(key))
