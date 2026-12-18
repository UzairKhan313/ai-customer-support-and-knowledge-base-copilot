import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
QuestionText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]
AnswerText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


def _unique(ids: list[uuid.UUID]) -> list[uuid.UUID]:
    return list(dict.fromkeys(ids))  # drop repeats, keep the order


DocumentIds = Annotated[list[uuid.UUID], Field(max_length=20), AfterValidator(_unique)]


class EvalDatasetCreate(BaseModel):
    name: Name
    description: Description | None = None


class EvalDatasetUpdate(BaseModel):
    name: Name | None = None
    description: Description | None = None


class EvalDatasetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    question_count: int
    created_at: datetime
    updated_at: datetime


class EvalQuestionCreate(BaseModel):
    question: QuestionText
    expected_answer: AnswerText
    relevant_document_ids: DocumentIds = []


class EvalQuestionUpdate(BaseModel):
    question: QuestionText | None = None
    expected_answer: AnswerText | None = None
    relevant_document_ids: DocumentIds | None = None


class EvalQuestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question: str
    expected_answer: str
    # May include documents deleted since: the UI shows them as "deleted document"
    relevant_document_ids: list[uuid.UUID]
    created_at: datetime


class ImportResult(BaseModel):
    imported: int
