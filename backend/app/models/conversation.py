import uuid
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.types import str_enum

if TYPE_CHECKING:
    from app.models.feedback import Feedback


class ConversationChannel(StrEnum):
    DASHBOARD = "dashboard"  # a team member testing the assistant (M36)
    WIDGET = "widget"  # a customer on the company's website (M4x)


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class UnansweredReason(StrEnum):
    """M50: why an answer probably didn't help (a gap in the knowledge base)."""

    NO_ANSWER = "no_answer"  # the assistant said "I don't know"
    LOW_CONFIDENCE = "low_confidence"  # it answered, but from weakly matching sources
    THUMBS_DOWN = "thumbs_down"  # the person rated it 👎


class FaithfulnessCheck(StrEnum):
    """M57: is every claim of an answer backed by its sources? Checked by the worker."""

    PENDING = "pending"  # queued, the worker hasn't checked it yet
    SUPPORTED = "supported"  # every claim is in the sources
    UNSUPPORTED = "unsupported"  # some claims aren't: possibly made up (flagged)
    FAILED = "failed"  # the check itself didn't work (LLM down, unreadable reply)


class Conversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "conversations"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    # Who started it. NULL for website visitors (widget) or if the user was deleted
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    channel: Mapped[ConversationChannel] = mapped_column(
        str_enum(ConversationChannel), default=ConversationChannel.DASHBOARD
    )
    # Who answers in this conversation (M43). NULL only if that assistant was deleted:
    # the conversation stays readable and the default assistant takes over
    assistant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("assistants.id", ondelete="SET NULL"), index=True
    )
    # Widget conversations (M46): the anonymous visitor's id, kept in their browser.
    # Only that visitor can continue or read the conversation.
    visitor_id: Mapped[str | None] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(200))  # first question, shortened
    # Sorts the conversation list (most recent activity first)
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    def __repr__(self) -> str:
        return f"<Conversation {self.title!r}>"


class Message(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "messages"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    # Copied from the conversation: analytics (M5x) count messages per org without a join
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[MessageRole] = mapped_column(str_enum(MessageRole))
    content: Mapped[str] = mapped_column(Text)
    # A SNAPSHOT of the sources (title, page, snippet...), not links to chunks: chunks are
    # deleted when a document is deleted or re-processed, but old answers must stay readable
    citations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    # Assistant messages only: which LLM answered and how it went (analytics, debugging)
    provider: Mapped[str | None] = mapped_column(String(50))
    model: Mapped[str | None] = mapped_column(String(100))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    # M50: assistant messages that probably didn't answer the question, and why
    is_unanswered: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    unanswered_reason: Mapped[UnansweredReason | None] = mapped_column(str_enum(UnansweredReason))
    # M57: the live hallucination check. NULL = not checked (switched off, "I don't know",
    # no sources). The score is the share of supported claims (NULL if it made none).
    faithfulness_check: Mapped[FaithfulnessCheck | None] = mapped_column(
        str_enum(FaithfulnessCheck), index=True
    )
    faithfulness_score: Mapped[float | None] = mapped_column(Float)
    # The claims the sources don't back, shown to the team under the answer
    unsupported_claims: Mapped[list[str] | None] = mapped_column(JSONB)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # M49: the rating of an answer (None = not rated). "selectin": loaded together with the
    # messages in one extra query, so reading it never needs a lazy load (not allowed in async)
    feedback: Mapped["Feedback | None"] = relationship(lazy="selectin", passive_deletes=True)

    def __repr__(self) -> str:
        return f"<Message {self.role} {self.content[:30]!r}>"
