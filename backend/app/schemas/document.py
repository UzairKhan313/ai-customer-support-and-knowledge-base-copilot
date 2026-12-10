import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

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
    uploaded_by_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
