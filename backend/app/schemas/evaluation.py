import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from app.models.evaluation import EvalRunStatus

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


# ---------- M54: retrieval check ----------


class RetrievalCheckRequest(BaseModel):
    """Which search to test. Empty = the app's own settings (.env)."""

    use_keyword: bool | None = None  # False = meaning (dense) search only, no hybrid
    use_rerank: bool | None = None
    top_k: int = Field(default=5, ge=1, le=20)  # results compared, like the chat's context


class SearchSettings(BaseModel):
    use_keyword: bool
    use_rerank: bool
    top_k: int


class RetrievalSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    questions: int
    hit_rate: float
    precision: float
    recall: float
    mrr: float


class FoundDocumentRead(BaseModel):
    document_id: uuid.UUID
    title: str
    relevant: bool


class QuestionRetrievalRead(BaseModel):
    question_id: uuid.UUID
    question: str
    relevant_document_ids: list[uuid.UUID]
    found: list[FoundDocumentRead]
    hit: bool
    precision: float
    recall: float
    reciprocal_rank: float
    first_relevant_rank: int | None


class RetrievalCheckRead(BaseModel):
    settings: SearchSettings
    summary: RetrievalSummaryRead
    skipped: int  # questions without relevant documents
    results: list[QuestionRetrievalRead]


# ---------- M55: evaluation runs ----------


class EvalRunCreate(RetrievalCheckRequest):
    """The search to test (same choices as the retrieval check)."""


class EvalRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dataset_id: uuid.UUID
    status: EvalRunStatus
    settings: SearchSettings
    question_count: int
    completed_count: int
    # Averages 0–1 (None = couldn't be measured): faithfulness, answer_relevancy,
    # context_precision, context_recall, hit_rate, retrieval_precision, retrieval_recall,
    # mrr, plus failed_questions and avg_answer_ms
    summary: dict[str, float | int | None] | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class EvalResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    position: int
    question_id: uuid.UUID | None
    question: str
    expected_answer: str
    answer: str | None
    sources: list[dict[str, Any]]
    latency_ms: int | None
    faithfulness: float | None
    answer_relevancy: float | None
    context_precision: float | None
    context_recall: float | None
    retrieval: dict[str, float] | None
    judgements: dict[str, Any]
    error: str | None


class EvalRunDetail(BaseModel):
    run: EvalRunRead
    dataset_name: str
    results: list[EvalResultRead]


# ---------- M56: experiments ----------

SetupKey = Literal["dense", "hybrid", "hybrid_rerank"]


class ExperimentCreate(BaseModel):
    setups: list[SetupKey] = Field(
        default=["dense", "hybrid", "hybrid_rerank"], min_length=2, max_length=3
    )
    top_k: int = Field(default=5, ge=1, le=20)
    # Also answer + grade every question for each setup (≈ 5 LLM calls × questions × setups)
    grade_answers: bool = False

    @field_validator("setups")
    @classmethod
    def different_setups(cls, setups: list[str]) -> list[str]:
        if len(set(setups)) != len(setups):
            raise ValueError("Choose different setups")
        return setups


class ExperimentSetupRead(BaseModel):
    key: SetupKey
    label: str
    settings: SearchSettings
    retrieval: RetrievalSummaryRead | None  # None when no question has relevant documents
    run: EvalRunRead | None  # with grade_answers: its evaluation run (M55)


class ExperimentRead(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    dataset_name: str | None = None  # in the single-experiment response
    top_k: int
    grade_answers: bool
    created_at: datetime
    setups: list[ExperimentSetupRead]
