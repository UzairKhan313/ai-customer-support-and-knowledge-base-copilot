import uuid

from pydantic import BaseModel, ConfigDict, Field


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=8, ge=1, le=50)


class SearchResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # built from RetrievedChunk

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    content: str
    chunk_index: int
    page_number: int | None
    heading: str | None
    score: float
