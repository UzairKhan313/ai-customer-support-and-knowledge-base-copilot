"""M29: turn a stored document into searchable chunks. Runs in the worker, never in a request."""

import logging
import uuid

from botocore.exceptions import BotoCoreError, ClientError
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.services import document_service
from app.services.chunking import chunk_pages, estimate_tokens
from app.services.dedup import compute_content_hash
from app.services.embeddings import EmbeddingService, embedding_input, get_embedding_service
from app.services.parsers import ParsedPage, ParseError, parse_document
from app.services.parsers.web_parser import fetch_and_parse_url
from app.services.storage_service import storage

logger = logging.getLogger(__name__)

# Already processed: running the job again changes nothing
_FINISHED = (DocumentStatus.READY, DocumentStatus.DUPLICATE)


class IngestionError(Exception):
    """Processing failed for a reason the user can act on. str(error) is shown in the UI."""


async def _load_pages(document: Document) -> list[ParsedPage]:
    """Get the document's text: fetch the web page, or download + parse the stored file."""
    if document.source_type == DocumentSourceType.URL:
        page = await fetch_and_parse_url(document.source_url)
        # The title was a placeholder made from the URL → use the page's real <title>
        if page.title and document.title == document_service.default_url_title(document.source_url):
            document.title = page.title[:500]
        return page.pages

    return await load_file(document.storage_key, document.source_type)


async def load_file(storage_key: str, source_type: DocumentSourceType) -> list[ParsedPage]:
    """Download + parse a stored file. Also used for replacement files (M62)."""
    try:
        data = await storage.download(storage_key)
    except FileNotFoundError as exc:
        raise IngestionError("The uploaded file is missing, please upload it again") from exc
    except (BotoCoreError, ClientError) as exc:
        raise IngestionError("File storage was unavailable, please retry") from exc
    # Parsing is CPU work → thread, so the worker can keep running other jobs
    return await run_in_threadpool(parse_document, source_type, data)


async def build_chunks(
    document: Document, pages: list[ParsedPage], embedder: EmbeddingService | None = None
) -> list[DocumentChunk]:
    """Chunk + embed: rows ready to be saved. The slow part, so nothing is written here."""
    chunks = chunk_pages(pages)
    if not chunks:
        raise IngestionError("No readable text found in this document")

    embedder = embedder or get_embedding_service()
    vectors = await embedder.aembed_documents(
        [embedding_input(chunk.text, chunk.heading) for chunk in chunks]
    )
    return [
        DocumentChunk(
            organization_id=document.organization_id,
            document_id=document.id,
            chunk_index=chunk.chunk_index,
            content=chunk.text,
            page_number=chunk.page_number,
            heading=chunk.heading,
            token_count=estimate_tokens(chunk.text),
            embedding=vector,
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]


async def replace_chunks(db: AsyncSession, document: Document, chunks: list[DocumentChunk]) -> None:
    """Swap all chunks of a document. Doesn't commit: the caller's transaction does."""
    await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    db.add_all(chunks)
    document.chunk_count = len(chunks)


async def _mark_failed(db: AsyncSession, document_id: uuid.UUID, message: str) -> None:
    # Undo the half-done work (hash, chunks...), then record why it failed
    await db.rollback()
    await db.execute(
        update(Document)
        .where(Document.id == document_id)
        .values(status=DocumentStatus.FAILED, error=message, chunk_count=0)
    )
    await db.commit()


async def ingest_document(
    db: AsyncSession, document_id: uuid.UUID, embedder: EmbeddingService | None = None
) -> DocumentStatus | None:
    """
    download/fetch → parse → dedupe → chunk → embed → save.
    Returns the final status, or None if the document was deleted in the meantime.

    Safe to run twice: finished documents are skipped, and a re-run replaces old chunks.
    Raises IntegrityError if another job saved the same content at the same moment
    → the caller retries, and the retry then marks this one as a duplicate.
    """
    document = await db.get(Document, document_id)
    if document is None:
        return None
    if document.status in _FINISHED:
        return document.status

    document.status = DocumentStatus.PROCESSING
    document.error = None
    await db.commit()  # visible in the UI right away

    try:
        pages = await _load_pages(document)

        content_hash = compute_content_hash(pages)
        original = await document_service.apply_content_hash(db, document, content_hash)
        if original is not None:
            await db.commit()
            logger.info("Document %s duplicates %s, skipped", document_id, original.id)
            return DocumentStatus.DUPLICATE

        chunks = await build_chunks(document, pages, embedder)
        # An earlier attempt may have left chunks behind: replace them
        await replace_chunks(db, document, chunks)
        document.status = DocumentStatus.READY
        await db.commit()  # chunks + status in ONE transaction: never "ready" without chunks
        logger.info("Document %s ready (%d chunks)", document_id, len(chunks))
        return DocumentStatus.READY

    except IntegrityError:
        await db.rollback()
        raise
    except (IngestionError, ParseError) as error:
        await _mark_failed(db, document_id, str(error))
        return DocumentStatus.FAILED
    except Exception:
        logger.exception("Unexpected error while ingesting document %s", document_id)
        await _mark_failed(db, document_id, "Unexpected error while processing this document")
        return DocumentStatus.FAILED
