import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.models.conversation import ConversationChannel, UnansweredReason
from app.models.feedback import FeedbackRating
from app.schemas.conversation import MessageRead


class UnansweredCounts(BaseModel):
    no_answer: int
    low_confidence: int
    thumbs_down: int


class RatingCounts(BaseModel):
    up: int
    down: int


class AnalyticsOverview(BaseModel):
    """M51: the headline numbers for a date range (one KPI card each in M52)."""

    start: date
    end: date
    conversations: int  # started in the range
    questions: int
    answers: int
    unanswered: int
    unanswered_by_reason: UnansweredCounts
    # Shares of answers, 0–1; None when there's nothing to divide by (no answers yet)
    unanswered_rate: float | None
    ratings: RatingCounts
    feedback_rate: float | None  # how many answers got a 👍 or 👎
    positive_rate: float | None  # 👍 out of all ratings
    avg_answer_ms: int | None


class DayCount(BaseModel):
    day: date
    questions: int
    unanswered: int


class UnansweredQuestion(BaseModel):
    """One flagged answer and the question that led to it."""

    message_id: uuid.UUID
    conversation_id: uuid.UUID
    channel: ConversationChannel
    question: str | None  # None only if the question was deleted
    answer: str
    reason: UnansweredReason
    rating: FeedbackRating | None
    comment: str | None  # what the person wrote with their 👎
    created_at: datetime
    # Can the current user open the whole conversation? Website chats: yes (M52 browser).
    # Dashboard chats are personal: only the person who had them.
    can_open: bool


class UnansweredPage(BaseModel):
    items: list[UnansweredQuestion]
    total: int


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    channel: ConversationChannel
    assistant_name: str | None  # None if that assistant was deleted
    questions: int
    unanswered: int
    unsupported: int = 0  # M57: answers flagged by the hallucination check
    created_at: datetime
    last_message_at: datetime


class ConversationPage(BaseModel):
    items: list[ConversationSummary]
    total: int


class ConversationDetail(BaseModel):
    conversation: ConversationSummary
    messages: list[MessageRead]
