import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.document import DocumentSourceType, DocumentStatus


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    source_type: DocumentSourceType
    status: DocumentStatus
    filename: str | None
    source_url: str | None
    content_type: str | None
    size_bytes: int | None
    chunk_count: int
    error: str | None
    duplicate_of_id: uuid.UUID | None
    uploaded_by_id: uuid.UUID | None
    is_updating: bool  # a new version is being processed; the old one still answers (M62)
    update_error: str | None
    last_checked_at: datetime | None
    content_updated_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DocumentUrlCreate(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    title: str | None = Field(default=None, max_length=500)


class ChunkRead(BaseModel):
    """One chunk, for the knowledge base detail view (M30). No embedding: 384 numbers."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chunk_index: int
    content: str
    page_number: int | None
    heading: str | None
    token_count: int
