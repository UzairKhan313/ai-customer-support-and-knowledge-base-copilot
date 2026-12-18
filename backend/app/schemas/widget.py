import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.assistant import AssistantAvatar
from app.models.conversation import MessageRole
from app.schemas.chat import CitationRead

# Made by the visitor's browser (a random UUID), stored in its localStorage
VisitorId = Annotated[
    str, StringConstraints(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
]


class WidgetConfig(BaseModel):
    """What the embed page needs to look like the assistant (M47). Nothing private."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    welcome_message: str
    theme_color: str
    avatar: AssistantAvatar


class WidgetChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    visitor_id: VisitorId
    conversation_id: uuid.UUID | None = None  # None → a new conversation


class WidgetMessage(BaseModel):
    """A message as the visitor sees it: no provider/model/latency details."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: MessageRole
    content: str
    citations: list[CitationRead]
    created_at: datetime
