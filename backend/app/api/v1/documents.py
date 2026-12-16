import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Query, UploadFile, status

from app.api.deps import CurrentOrg, CurrentUser
from app.core.config import settings
from app.core.database import DbSession
from app.core.queue import QueueUnavailableError, enqueue
from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.schemas.document import ChunkRead, DocumentRead, DocumentUrlCreate
from app.services import document_service
from app.services.document_service import (
    DocumentError,
    FileTooLargeError,
    InvalidFileError,
    InvalidUrlError,
    StorageUnavailableError,
    UnsupportedFileError,
)

router = APIRouter(tags=["documents"])
logger = logging.getLogger(__name__)


_STATUS_BY_ERROR: dict[type[DocumentError], int] = {
    UnsupportedFileError: status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
    InvalidFileError: status.HTTP_400_BAD_REQUEST,
    InvalidUrlError: status.HTTP_400_BAD_REQUEST,
    FileTooLargeError: status.HTTP_413_CONTENT_TOO_LARGE,
    StorageUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
}


async def _queue_ingestion(document_id: uuid.UUID) -> bool:
    """Ask the worker to process the document (M29). False if Redis is down."""
    try:
        await enqueue("ingest_document_task", str(document_id))
    except QueueUnavailableError:
        # The document is saved (status pending): the user can press "retry" later
        logger.warning("Could not queue document %s for processing", document_id)
        return False
    return True


async def _get_or_404(db: DbSession, org: CurrentOrg, document_id: uuid.UUID) -> Document:
    document = await document_service.get_document(db, org.organization.id, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return document


@router.post("/upload", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    org: CurrentOrg,
    current_user: CurrentUser,
    db: DbSession,
    file: UploadFile,
    title: Annotated[str | None, Form(max_length=500)] = None,
) -> Document:
    # Read at most limit + 1 bytes: enough to detect "too large" without loading a huge file
    data = await file.read(settings.max_upload_bytes + 1)
    try:
        document = await document_service.create_uploaded_document(
            db, org.organization.id, current_user.id, file.filename or "upload", data, title
        )
    except DocumentError as error:
        raise HTTPException(status_code=_STATUS_BY_ERROR[type(error)], detail=str(error)) from None

    await _queue_ingestion(document.id)
    return document


@router.post("/url", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def add_url_document(
    data: DocumentUrlCreate, org: CurrentOrg, current_user: CurrentUser, db: DbSession
) -> Document:
    try:
        document = await document_service.create_url_document(
            db, org.organization.id, current_user.id, data.url, data.title
        )
    except DocumentError as error:
        raise HTTPException(status_code=_STATUS_BY_ERROR[type(error)], detail=str(error)) from None
    await _queue_ingestion(document.id)
    return document


@router.get("", response_model=list[DocumentRead])
async def list_documents(
    org: CurrentOrg,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Document]:
    return await document_service.list_documents(db, org.organization.id, limit, offset)


@router.get("/{document_id}", response_model=DocumentRead)
async def get_document(document_id: uuid.UUID, org: CurrentOrg, db: DbSession) -> Document:
    return await _get_or_404(db, org, document_id)


@router.get("/{document_id}/chunks", response_model=list[ChunkRead])
async def list_document_chunks(
    document_id: uuid.UUID,
    org: CurrentOrg,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[DocumentChunk]:
    document = await _get_or_404(db, org, document_id)  # 404 for other tenants' documents
    return await document_service.list_chunks(db, document, limit, offset)


@router.post(
    "/{document_id}/retry", response_model=DocumentRead, status_code=status.HTTP_202_ACCEPTED
)
async def retry_document(document_id: uuid.UUID, org: CurrentOrg, db: DbSession) -> Document:
    document = await _get_or_404(db, org, document_id)
    if not document_service.can_retry(document):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only failed, pending or orphaned duplicate documents can be retried",
        )
    document = await document_service.reset_for_retry(db, document)
    if not await _queue_ingestion(document.id):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The job queue is unavailable, please try again later",
        )
    return document


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: uuid.UUID, org: CurrentOrg, db: DbSession) -> None:
    document = await _get_or_404(db, org, document_id)
    successor = await document_service.delete_document(db, document)
    if successor is not None:
        await _queue_ingestion(successor.id)  # a duplicate took over: process it now
