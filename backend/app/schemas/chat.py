import uuid

from pydantic import BaseModel, ConfigDict, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    assistant_id: uuid.UUID | None = None  # None → the organization's default assistant


class CitationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    number: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page_number: int | None
    heading: str | None
    snippet: str
    score: float


class AskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    answer: str
    citations: list[CitationRead]
    provider: str | None
    model: str | None
