"""
M62: keep the knowledge base up to date when a policy changes.

- Replace a file: the user uploads a new version of a document.
- Re-check a web page: on request, or automatically every URL_REFRESH_HOURS.

Both update the SAME document (its id, title and links stay) and work the same way:

    request ──► update_started_at = now ──► job queued
    worker: load ─► unchanged page? stop ─► chunk ─► embed ─► swap old chunks for new ones

The old version keeps answering until the swap, which is ONE transaction: a customer never
gets a mix of both versions, or nothing. If anything fails, the old version simply stays
and `update_error` says why.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.document import UPDATE_TIMEOUT, Document, DocumentSourceType, DocumentStatus
from app.services import document_service, ingestion_service
from app.services.dedup import compute_content_hash
from app.services.document_service import DocumentError, StorageUnavailableError
from app.services.embeddings import EmbeddingService
from app.services.ingestion_service import IngestionError
from app.services.parsers import ParseError
from app.services.parsers.web_parser import fetch_and_parse_url
from app.services.storage_service import replacement_key, storage

logger = logging.getLogger(__name__)

MAX_PAGES_PER_SWEEP = 100  # the rest waits for the next sweep


class NotUpdatableError(DocumentError):  # 409
    pass


# ---------- Requesting an update (API) ----------


async def _lock(db: AsyncSession, document_id: uuid.UUID) -> Document | None:
    """The document's CURRENT row, locked until commit/rollback. None if it was deleted."""
    return await db.get(Document, document_id, with_for_update=True, populate_existing=True)


def _require_ready(document: Document | None) -> Document:
    if document is None or document.status != DocumentStatus.READY:
        raise NotUpdatableError("Only documents that are ready can be updated")
    return document


async def request_replacement(
    db: AsyncSession, document: Document, filename: str, data: bytes
) -> Document:
    """Store the new version's file next to the current one. The worker does the rest."""
    if document.source_type == DocumentSourceType.URL:
        raise NotUpdatableError("Web pages can't be replaced with a file, refresh them instead")
    _require_ready(document)
    source_type, content_type = document_service.validate_upload(filename, data)
    original_name = document_service.display_filename(filename)
    key = replacement_key(document.organization_id, document.id, original_name)

    try:
        await storage.upload(key, data, content_type)
    except (BotoCoreError, ClientError) as exc:
        raise StorageUnavailableError(
            "File storage is unavailable, please try again later"
        ) from exc

    try:
        locked = _require_ready(await _lock(db, document.id))
        superseded = locked.pending_file  # an earlier replacement still waiting: newest wins
        locked.pending_file = {
            "storage_key": key,
            "filename": original_name,
            "content_type": content_type,
            "size_bytes": len(data),
            "source_type": source_type.value,
        }
        locked.update_started_at = datetime.now(UTC)
        locked.update_error = None
        await db.commit()
    except Exception:
        await db.rollback()
        await document_service.delete_stored_file(key)
        raise

    if superseded:
        await document_service.delete_stored_file(superseded["storage_key"])
    await db.refresh(locked)
    return locked


async def request_refresh(db: AsyncSession, document: Document) -> Document:
    """Ask for a web page to be fetched again now."""
    if document.source_type != DocumentSourceType.URL:
        raise NotUpdatableError("Only web pages can be refreshed, replace the file instead")
    locked = _require_ready(await _lock(db, document.id))
    locked.update_started_at = datetime.now(UTC)
    locked.update_error = None
    await db.commit()
    await db.refresh(locked)
    return locked


# ---------- Ending an update without new content ----------


async def abandon_update(
    db: AsyncSession, document_id: uuid.UUID, started_at: datetime, error: str | None
) -> bool:
    """
    Stop an update and keep the old version. Does nothing (False) if a newer update
    has started since: that one decides what happens.
    """
    await db.rollback()  # undo half-done work
    document = await _lock(db, document_id)
    if document is None or document.update_started_at != started_at:
        await db.rollback()
        return False
    pending = document.pending_file
    document.pending_file = None
    document.update_started_at = None
    document.update_error = error
    if document.source_type == DocumentSourceType.URL:
        document.last_checked_at = datetime.now(UTC)  # try again at the next interval
    await db.commit()
    if pending:
        await document_service.delete_stored_file(pending["storage_key"])
    return True


# ---------- Doing the update (worker) ----------


async def update_document(
    db: AsyncSession, document_id: uuid.UUID, embedder: EmbeddingService | None = None
) -> str:
    """
    Returns "updated", "unchanged", "failed" or "skipped" (nothing to do any more).
    Raises IntegrityError if another job saved the same content at the same moment
    → the caller retries, and the retry then reports the duplicate.
    """
    document = await db.get(Document, document_id)
    if (
        document is None
        or document.status != DocumentStatus.READY
        or document.update_started_at is None
    ):
        return "skipped"
    started_at = document.update_started_at
    pending = document.pending_file
    organization_id = document.organization_id
    old_hash = document.content_hash
    await db.commit()  # don't keep a transaction open during the slow part

    try:
        if pending:
            pages = await ingestion_service.load_file(
                pending["storage_key"], DocumentSourceType(pending["source_type"])
            )
        elif document.source_type == DocumentSourceType.URL:
            pages = (await fetch_and_parse_url(document.source_url)).pages
        else:
            raise IngestionError("The new file is missing, please upload it again")

        content_hash = compute_content_hash(pages)
        # A file is always processed: same words, but maybe other pages (used in citations)
        if not pending and content_hash == old_hash:
            finished = await abandon_update(db, document_id, started_at, error=None)
            return "unchanged" if finished else "skipped"

        twin = await document_service.find_original_document(
            db, organization_id, content_hash, document_id
        )
        if twin is not None:
            raise IngestionError(
                f'The new version has the same content as "{twin.title}", so the old version '
                "was kept. Delete this document if you don't need it any more."
            )
        await db.commit()

        chunks = await ingestion_service.build_chunks(document, pages, embedder)

        # The swap. Lock first: the document may have been deleted or updated again meanwhile
        locked = await _lock(db, document_id)
        if locked is None or locked.update_started_at != started_at:
            await db.rollback()
            return "skipped"
        old_key = locked.storage_key
        await ingestion_service.replace_chunks(db, locked, chunks)
        if content_hash != locked.content_hash:
            await _detach_duplicates(db, document_id)
        locked.content_hash = content_hash
        if pending:
            locked.storage_key = pending["storage_key"]
            locked.filename = pending["filename"]
            locked.content_type = pending["content_type"]
            locked.size_bytes = pending["size_bytes"]
            locked.source_type = DocumentSourceType(pending["source_type"])
            locked.pending_file = None
        now = datetime.now(UTC)
        if locked.source_type == DocumentSourceType.URL:
            locked.last_checked_at = now
        locked.content_updated_at = now
        locked.update_started_at = None
        locked.update_error = None
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise
    except (IngestionError, ParseError) as error:
        failed = await abandon_update(db, document_id, started_at, str(error))
        return "failed" if failed else "skipped"
    except Exception:
        logger.exception("Unexpected error while updating document %s", document_id)
        failed = await abandon_update(
            db, document_id, started_at, "Unexpected error while processing the new version"
        )
        return "failed" if failed else "skipped"

    if pending:
        await document_service.delete_stored_file(old_key)
    logger.info("Document %s updated (%d chunks)", document_id, len(chunks))
    return "updated"


async def _detach_duplicates(db: AsyncSession, document_id: uuid.UUID) -> None:
    """
    Copies of the OLD content no longer duplicate this document. They aren't processed
    automatically (unlike when a document is deleted): that would bring the outdated
    policy straight back into the answers. The user can still choose "retry" on them.
    """
    await db.execute(
        update(Document)
        .where(Document.duplicate_of_id == document_id)
        .values(duplicate_of_id=None)
        .execution_options(synchronize_session=False)
    )


# ---------- The scheduled sweep (worker) ----------


async def fail_lost_updates(db: AsyncSession) -> int:
    """Updates whose job never finished (worker stopped...): say so instead of hiding it."""
    rows = await db.execute(
        select(Document.id, Document.update_started_at).where(
            Document.update_started_at < datetime.now(UTC) - UPDATE_TIMEOUT
        )
    )
    lost = rows.all()
    for document_id, started_at in lost:
        await abandon_update(
            db, document_id, started_at, "The update didn't finish, please try again"
        )
    return len(lost)


async def claim_due_pages(db: AsyncSession) -> list[uuid.UUID]:
    """Mark the web pages not checked for URL_REFRESH_HOURS as updating, oldest first."""
    if settings.url_refresh_hours <= 0:
        return []
    now = datetime.now(UTC)
    last_check = func.coalesce(Document.last_checked_at, Document.created_at)
    documents = await db.scalars(
        select(Document)
        .where(
            Document.source_type == DocumentSourceType.URL,
            Document.status == DocumentStatus.READY,
            Document.update_started_at.is_(None),
            last_check <= now - timedelta(hours=settings.url_refresh_hours),
        )
        .order_by(last_check)
        .limit(MAX_PAGES_PER_SWEEP)
        .with_for_update(skip_locked=True)
    )
    claimed = []
    for document in documents:
        document.update_started_at = now
        claimed.append(document.id)
    await db.commit()
    return claimed
