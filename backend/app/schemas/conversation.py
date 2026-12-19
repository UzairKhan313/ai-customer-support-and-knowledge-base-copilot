import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.conversation import (
    ConversationChannel,
    FaithfulnessCheck,
    MessageRole,
    UnansweredReason,
)
from app.schemas.chat import CitationRead
from app.schemas.feedback import FeedbackRead


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    assistant_id: uuid.UUID | None = None  # None → the organization's default assistant


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    channel: ConversationChannel
    assistant_id: uuid.UUID | None
    created_at: datetime
    last_message_at: datetime


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: MessageRole
    content: str
    citations: list[CitationRead]  # validated from the stored JSON snapshot
    provider: str | None
    model: str | None
    latency_ms: int | None
    created_at: datetime
    feedback: FeedbackRead | None = None  # M49: the rating of an answer, if any
    # M50: the answer probably didn't help, and why (assistant messages only)
    is_unanswered: bool = False
    unanswered_reason: UnansweredReason | None = None
    # M57: the live hallucination check (None = not checked)
    faithfulness_check: FaithfulnessCheck | None = None
    faithfulness_score: float | None = None
    unsupported_claims: list[str] | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: uuid.UUID | None = None  # None → start a new conversation
    # Who answers a NEW conversation (None → the default). An existing conversation
    # always keeps its own assistant, so this is ignored then.
    assistant_id: uuid.UUID | None = None


class ChatResponse(BaseModel):
    conversation_id: uuid.UUID
    user_message: MessageRead
    assistant_message: MessageRead
