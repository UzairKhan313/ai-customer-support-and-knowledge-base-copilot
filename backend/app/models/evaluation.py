import uuid

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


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
