import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import UUIDPrimaryKeyMixin


class RetrievalLog(UUIDPrimaryKeyMixin, Base):
    """
    M42: what the retrieval pipeline did for ONE answer: the question, what was actually
    searched after rewriting, which chunks were found with their scores, and how long each
    stage took. For debugging answers (Debug panel) and, later, analytics and evaluation.
    Chunks are stored as a SNAPSHOT (title, page, snippet): they may be deleted later.
    """

    __tablename__ = "retrieval_logs"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    # NULL for one-off questions (POST /chat/ask) that don't belong to a conversation
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    # The assistant message this retrieval produced (one log per answer)
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), unique=True
    )
    question: Mapped[str] = mapped_column(Text)  # as the user typed it
    search_query: Mapped[str] = mapped_column(Text)  # after rewriting (M40)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)  # stages on/off, top_k (M41)
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)  # chunks given to the LLM
    candidates: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)  # search order, pre-rerank
    timings_ms: Mapped[dict[str, int]] = mapped_column(JSONB)  # rewrite / search / rerank
    answer_ms: Mapped[int | None] = mapped_column(Integer)  # LLM time, for the full picture

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"<RetrievalLog {self.search_query[:30]!r}>"
