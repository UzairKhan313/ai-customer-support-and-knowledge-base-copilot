import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.types import str_enum


class EvalDataset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    M53: a named set of test questions with known answers, like the answer key of an exam.
    The evaluation runs (M54–M56) ask the assistant these questions and grade the results.
    """

    __tablename__ = "eval_datasets"
    __table_args__ = (UniqueConstraint("organization_id", "name"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)

    def __repr__(self) -> str:
        return f"<EvalDataset {self.name!r}>"


class EvalQuestion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "eval_questions"

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eval_datasets.id", ondelete="CASCADE"), index=True
    )
    # Copied from the dataset: every query stays scoped by organization (tenant safety)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    question: Mapped[str] = mapped_column(Text)
    # The correct answer, in your own words: the reference the answers are graded against
    expected_answer: Mapped[str] = mapped_column(Text)
    # The documents that contain the answer: did search find them? (M54 retrieval metrics).
    # A plain list, not foreign keys: a deleted document must not delete the question.
    relevant_document_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid), default=list, server_default="{}"
    )

    def __repr__(self) -> str:
        return f"<EvalQuestion {self.question[:30]!r}>"


class EvalRunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class EvalExperiment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    M56: the same dataset searched with several setups (meaning only, hybrid, + reranker),
    compared side by side. The search scores are computed at once (no LLM, free); with
    `grade_answers`, each setup also gets an evaluation run (M55), run one after another.
    """

    __tablename__ = "eval_experiments"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eval_datasets.id", ondelete="CASCADE"), index=True
    )
    top_k: Mapped[int] = mapped_column(Integer)
    # In order: [{"key": "hybrid", "label": "Hybrid", "settings": {...}, "retrieval": {...}}]
    setups: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    grade_answers: Mapped[bool] = mapped_column(Boolean, default=False)


class EvalRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    M55: one evaluation of a dataset: every question answered by the assistant, then graded
    by a judge LLM (RAGAS-style metrics). Runs in the worker; the page shows its progress.
    """

    __tablename__ = "eval_runs"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eval_datasets.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[EvalRunStatus] = mapped_column(
        str_enum(EvalRunStatus), default=EvalRunStatus.QUEUED
    )
    # The search that was tested: {"use_keyword": true, "use_rerank": true, "top_k": 5}
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB)
    question_count: Mapped[int] = mapped_column(Integer)
    completed_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Averages, once finished: {"faithfulness": 0.91, ..., "hit_rate": 1.0, ...}
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # M56: set when the run is one setup of an experiment (deleted with the experiment)
    experiment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("eval_experiments.id", ondelete="CASCADE"), index=True
    )
    setup_key: Mapped[str | None] = mapped_column(String(40))


class EvalResult(UUIDPrimaryKeyMixin, Base):
    """One question of a run: the answer it got and its scores (None = couldn't be measured)."""

    __tablename__ = "eval_results"

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), index=True
    )
    # Kept if the question is edited or deleted later: the run shows what was asked THEN
    question_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("eval_questions.id", ondelete="SET NULL")
    )
    position: Mapped[int] = mapped_column(Integer)  # order in the dataset
    question: Mapped[str] = mapped_column(Text)
    expected_answer: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # title + text
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    faithfulness: Mapped[float | None] = mapped_column(Float)
    answer_relevancy: Mapped[float | None] = mapped_column(Float)
    context_precision: Mapped[float | None] = mapped_column(Float)
    context_recall: Mapped[float | None] = mapped_column(Float)
    # M54 search scores, when the question has relevant documents
    retrieval: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # What the judge decided (claims, statements…), to see WHY a score is low
    judgements: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
