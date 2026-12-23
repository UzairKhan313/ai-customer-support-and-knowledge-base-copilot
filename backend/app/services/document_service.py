import logging
import uuid
from urllib.parse import urlsplit

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.services.storage_service import document_key, storage
from app.services.url_safety import UnsafeUrlError, ensure_public_url

logger = logging.getLogger(__name__)

# extension → (type, the content type WE store; never trust the client's)
ALLOWED_FILES: dict[str, tuple[DocumentSourceType, str]] = {
    ".pdf": (DocumentSourceType.PDF, "application/pdf"),
    ".docx": (
        DocumentSourceType.DOCX,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    ".txt": (DocumentSourceType.TXT, "text/plain"),
}


# ---------- Errors (the route maps each to an HTTP status) ----------


class DocumentError(Exception):
    """Base class. str(error) is safe to show to the user."""


class UnsupportedFileError(DocumentError):  # 415
    pass


class InvalidFileError(DocumentError):  # 400
    pass


class FileTooLargeError(DocumentError):  # 413
    pass


class StorageUnavailableError(DocumentError):  # 503
    pass


class InvalidUrlError(DocumentError):  # 400
    pass


# ---------- Validation (pure functions: easy to test) ----------


def _base_name(filename: str) -> str:
    """'C:\\docs\\policy.pdf' -> 'policy.pdf' (browsers sometimes send full paths)."""
    return filename.replace("\\", "/").rsplit("/", 1)[-1].strip()


def display_filename(filename: str) -> str:
    """The name we store and show (fits the column)."""
    return _base_name(filename)[:255]


def _extension(filename: str) -> str:
    name = _base_name(filename)
    return name[name.rfind(".") :].lower() if "." in name else ""


def _content_matches(source_type: DocumentSourceType, data: bytes) -> bool:
    """Check the real bytes ("magic bytes"), not the name."""
    if source_type is DocumentSourceType.PDF:
        return data.startswith(b"%PDF-")
    if source_type is DocumentSourceType.DOCX:
        return data.startswith(b"PK\x03\x04")  # a DOCX is a ZIP archive
    # Text: binary files contain NUL bytes, real text doesn't
    return b"\x00" not in data[:8192]


def validate_upload(filename: str, data: bytes) -> tuple[DocumentSourceType, str]:
    """Return (source_type, content_type) or raise a DocumentError."""
    if len(data) > settings.max_upload_bytes:
        raise FileTooLargeError(f"Files can be at most {settings.max_upload_size_mb} MB")

    extension = _extension(filename)
    if extension not in ALLOWED_FILES:
        raise UnsupportedFileError("Only PDF, DOCX and TXT files are supported")

    if not data:
        raise InvalidFileError("The file is empty")

    source_type, content_type = ALLOWED_FILES[extension]
    if not _content_matches(source_type, data):
        raise InvalidFileError(f"This is not a valid {extension[1:].upper()} file")

    return source_type, content_type


def default_title(filename: str) -> str:
    """'Return Policy.pdf' -> 'Return Policy'"""
    name = _base_name(filename)
    stem = name[: name.rfind(".")] if "." in name else name
    return stem.strip() or "Untitled document"


# ---------- Create ----------


def default_url_title(url: str) -> str:
    """'https://techstore.com/help/faq/' -> 'techstore.com/help/faq'"""
    parts = urlsplit(url)
    return f"{parts.hostname}{parts.path.rstrip('/')}"[:500]


async def create_url_document(
    db: AsyncSession,
    organization_id: uuid.UUID,
    uploaded_by_id: uuid.UUID,
    url: str,
    title: str | None = None,
) -> Document:
    """Save a web page as a pending document. Fetching happens in the worker (M29)."""
    try:
        safe_url = await ensure_public_url(url)  # instant feedback for bad/private URLs
    except UnsafeUrlError as error:
        raise InvalidUrlError(str(error)) from error

    document = Document(
        organization_id=organization_id,
        uploaded_by_id=uploaded_by_id,
        title=((title or "").strip() or default_url_title(safe_url))[:500],
        source_type=DocumentSourceType.URL,
        status=DocumentStatus.PENDING,
        source_url=safe_url,
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)
    return document


async def create_uploaded_document(
    db: AsyncSession,
    organization_id: uuid.UUID,
    uploaded_by_id: uuid.UUID,
    filename: str,
    data: bytes,
    title: str | None = None,
) -> Document:
    source_type, content_type = validate_upload(filename, data)
    original_name = display_filename(filename)

    document = Document(
        organization_id=organization_id,
        uploaded_by_id=uploaded_by_id,
        title=((title or "").strip() or default_title(original_name))[:500],
        source_type=source_type,
        status=DocumentStatus.PENDING,
        filename=original_name,
        content_type=content_type,
        size_bytes=len(data),
    )
    db.add(document)
    await db.flush()  # INSERT now → document.id exists for the storage key

    document.storage_key = document_key(organization_id, document.id, original_name)

    # 1) Store the bytes. If that fails, roll back: no row without its file.
    try:
        await storage.upload(document.storage_key, data, content_type)
    except (BotoCoreError, ClientError) as exc:
        await db.rollback()
        raise StorageUnavailableError(
            "File storage is unavailable, please try again later"
        ) from exc

    # 2) Make the row permanent. If THAT fails, remove the file we just stored.
    try:
        await db.commit()
    except Exception:
        await storage.delete(document.storage_key)
        raise

    await db.refresh(document)
    return document


# ---------- Read ----------


# ---------- Duplicate detection (used by the worker, M29) ----------

_INACTIVE_STATUSES = (DocumentStatus.FAILED, DocumentStatus.DUPLICATE)


async def find_original_document(
    db: AsyncSession, organization_id: uuid.UUID, content_hash: str, exclude_id: uuid.UUID
) -> Document | None:
    """An ACTIVE document in the same organization with exactly this content, if any."""
    result = await db.execute(
        select(Document)
        .where(
            Document.organization_id == organization_id,
            Document.content_hash == content_hash,
            Document.id != exclude_id,
            Document.status.not_in(_INACTIVE_STATUSES),
        )
        .order_by(Document.created_at)
        .limit(1)
    )
    return result.scalar_one_or_none()


async def apply_content_hash(
    db: AsyncSession, document: Document, content_hash: str
) -> Document | None:
    """
    Store the document's content hash. If the organization already has an active document
    with the same content, mark this one DUPLICATE and return the original.

    Flushes but doesn't commit. If another worker registered the same hash at the same moment,
    the flush raises IntegrityError (unique index) → the job is retried and then sees the original.
    """
    original = await find_original_document(db, document.organization_id, content_hash, document.id)
    document.content_hash = content_hash
    if original is not None:
        document.status = DocumentStatus.DUPLICATE
        document.duplicate_of_id = original.id
    await db.flush()
    return original


async def list_documents(
    db: AsyncSession, organization_id: uuid.UUID, limit: int = 50, offset: int = 0
) -> list[Document]:
    result = await db.execute(
        select(Document)
        .where(Document.organization_id == organization_id)
        .order_by(Document.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all())


async def get_document(
    db: AsyncSession, organization_id: uuid.UUID, document_id: uuid.UUID
) -> Document | None:
    # ALWAYS filter by organization: another tenant's document must look like it doesn't exist
    result = await db.execute(
        select(Document).where(
            Document.id == document_id, Document.organization_id == organization_id
        )
    )
    return result.scalar_one_or_none()


async def list_chunks(
    db: AsyncSession, document: Document, limit: int = 50, offset: int = 0
) -> list[DocumentChunk]:
    """A document's chunks in reading order (the caller already checked the document's org)."""
    result = await db.execute(
        select(DocumentChunk)
        .where(
            DocumentChunk.document_id == document.id,
            DocumentChunk.organization_id == document.organization_id,
        )
        .order_by(DocumentChunk.chunk_index)
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all())


# ---------- Retry (M29) ----------

RETRYABLE_STATUSES = (DocumentStatus.FAILED, DocumentStatus.PENDING)


def can_retry(document: Document) -> bool:
    """Failed / stuck documents, and duplicates whose original no longer exists."""
    if document.status in RETRYABLE_STATUSES:
        return True
    # duplicate_of_id becomes NULL when the original is deleted (ON DELETE SET NULL)
    return document.status == DocumentStatus.DUPLICATE and document.duplicate_of_id is None


async def reset_for_retry(db: AsyncSession, document: Document) -> Document:
    """Put a failed (or stuck pending) document back in the queue's starting state."""
    document.status = DocumentStatus.PENDING
    document.error = None
    document.content_hash = None  # recomputed by the worker
    document.duplicate_of_id = None
    document.chunk_count = 0
    await db.commit()
    await db.refresh(document)
    return document


# ---------- Delete ----------


async def _promote_duplicate(db: AsyncSession, original: Document) -> Document | None:
    """
    The original is about to be deleted: its oldest duplicate takes its place (back to
    pending, so the worker processes it), and the other duplicates now point to that one.
    Without this, the content would silently disappear from the knowledge base.
    """
    result = await db.execute(
        select(Document)
        .where(
            Document.duplicate_of_id == original.id,
            Document.status == DocumentStatus.DUPLICATE,
        )
        .order_by(Document.created_at, Document.id)
    )
    duplicates = list(result.scalars().all())
    if not duplicates:
        return None

    successor, *others = duplicates

    successor.status = DocumentStatus.PENDING
    successor.error = None
    successor.content_hash = None  # recomputed by the worker
    successor.duplicate_of_id = None
    successor.chunk_count = 0
    for duplicate in others:
        duplicate.duplicate_of_id = successor.id
    return successor


async def delete_stored_file(storage_key: str | None) -> None:
    """Best effort: a leftover file is only wasted space, never worth an error."""
    if not storage_key:
        return
    try:
        await storage.delete(storage_key)
    except (BotoCoreError, ClientError):
        logger.warning("Could not delete stored file %s (left orphaned)", storage_key)


async def delete_document(db: AsyncSession, document: Document) -> Document | None:
    """
    Delete a document and its file. If it had duplicates, the oldest one takes over:
    it's returned so the caller can queue it for processing.
    """
    storage_keys = [document.storage_key]
    if document.pending_file:  # deleted while a replacement was waiting (M62)
        storage_keys.append(document.pending_file["storage_key"])
    successor = await _promote_duplicate(db, document)

    # Row first: worst case is an orphan file, never a document pointing to nothing.
    # Promotion + delete in ONE transaction: never "original gone, nobody took over".
    await db.delete(document)
    await db.commit()

    for storage_key in storage_keys:
        await delete_stored_file(storage_key)

    return successor
