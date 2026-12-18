import uuid
from enum import StrEnum

from sqlalchemy import ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.types import str_enum


class FeedbackRating(StrEnum):
    UP = "up"
    DOWN = "down"


class Feedback(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """M49: a rating of one answer. One per answer: rating again changes it."""

    __tablename__ = "feedback"

    # Copied from the message: analytics (M51) count ratings per org without a join
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), unique=True
    )
    rating: Mapped[FeedbackRating] = mapped_column(str_enum(FeedbackRating))
    # Only for thumbs down: what was wrong, in the person's own words
    comment: Mapped[str | None] = mapped_column(Text)

    def __repr__(self) -> str:
        return f"<Feedback {self.rating} on {self.message_id}>"
