import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, computed_field


class LoggedChunk(BaseModel):
    rank: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page_number: int | None
    heading: str | None
    score: float
    snippet: str
    search_rank: int | None = None  # final results only: the position before reranking


class RetrievalLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    message_id: uuid.UUID | None
    question: str
    search_query: str
    config: dict[str, bool | int]
    results: list[LoggedChunk]
    candidates: list[LoggedChunk]
    timings_ms: dict[str, int]
    answer_ms: int | None
    created_at: datetime

    @computed_field
    @property
    def rewritten(self) -> bool:
        return self.search_query != self.question
