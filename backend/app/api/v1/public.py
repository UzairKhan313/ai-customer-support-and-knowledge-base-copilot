"""
M46: the API the website widget calls. No login: website visitors are anonymous.
Every endpoint needs the assistant's public key from an allowed website (M45), and
sending a message is rate limited per visitor and per IP address.
"""

import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.api.v1.streaming import answer_events
from app.api.widget_deps import Widget
from app.core.config import settings
from app.core.database import DbSession
from app.core.rate_limit import RateLimiter, get_rate_limiter
from app.models.assistant import Assistant
from app.models.conversation import Conversation, ConversationChannel, Message
from app.models.feedback import Feedback
from app.schemas.feedback import FeedbackRead
from app.schemas.widget import (
    VisitorId,
    WidgetChatRequest,
    WidgetConfig,
    WidgetFeedbackCreate,
    WidgetMessage,
)
from app.services import assistant_service, conversation_service, feedback_service

router = APIRouter(tags=["public widget"])


@router.get("/assistant", response_model=WidgetConfig)
async def get_widget_config(widget: Widget) -> Assistant:
    """Name, welcome message, colour and icon: what the chat window looks like (M47)."""
    return widget.assistant


async def visitor_conversation(
    widget: Widget, db: DbSession, conversation_id: uuid.UUID, visitor_id: str
) -> Conversation:
    conversation = await conversation_service.get_visitor_conversation(
        db, widget.assistant.id, visitor_id, conversation_id
    )
    if conversation is None:  # someone else's, another assistant's, or deleted
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conversation


@router.get("/conversations/{conversation_id}/messages", response_model=list[WidgetMessage])
async def list_visitor_messages(
    conversation_id: uuid.UUID,
    visitor_id: Annotated[VisitorId, Query()],
    widget: Widget,
    db: DbSession,
) -> list[Message]:
    """The visitor's earlier messages, so a page reload doesn't lose the chat."""
    conversation = await visitor_conversation(widget, db, conversation_id, visitor_id)
    return await conversation_service.list_messages(db, conversation)


def client_ip(request: Request) -> str:
    # Behind a proxy (M5x deployment) uvicorn's --proxy-headers puts the real IP here
    return request.client.host if request.client else "unknown"


async def enforce_rate_limit(
    data: WidgetChatRequest,
    widget: Widget,
    request: Request,
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> None:
    """
    Per visitor (one person typing fast) AND per IP address (a script inventing new visitor
    ids). Checked BEFORE streaming, so the answer is a real HTTP 429 with Retry-After.
    """
    checks = [
        (
            f"rl:widget:visitor:{widget.assistant.id}:{data.visitor_id}",
            settings.widget_rate_limit_per_visitor,
        ),
        (f"rl:widget:ip:{client_ip(request)}", settings.widget_rate_limit_per_ip),
    ]
    for key, limit in checks:
        retry_after = await limiter.hit(key, limit)
        if retry_after is not None:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many messages. Please wait {retry_after} seconds.",
                headers={"Retry-After": str(retry_after)},
            )


async def widget_conversation(
    data: WidgetChatRequest, widget: Widget, db: DbSession
) -> Conversation | None:
    """Checked before streaming too (a 404 can't be sent once the stream has started)."""
    if data.conversation_id is None:
        return None
    return await visitor_conversation(widget, db, data.conversation_id, data.visitor_id)


@router.post(
    "/chat/stream",
    response_class=EventSourceResponse,
    dependencies=[Depends(enforce_rate_limit)],
)
async def widget_chat_stream(
    data: WidgetChatRequest,
    widget: Widget,
    db: DbSession,
    conversation: Annotated[Conversation | None, Depends(widget_conversation)],
) -> AsyncIterator[ServerSentEvent]:
    """A visitor's question, answered word by word (same events as the dashboard chat)."""
    question = data.question.strip()
    history = []
    if conversation is None:
        conversation = await conversation_service.create_conversation(
            db,
            widget.organization_id,
            None,  # no user: an anonymous visitor
            title=question,
            channel=ConversationChannel.WIDGET,
            assistant_id=widget.assistant.id,
            visitor_id=data.visitor_id,
        )
    else:
        history = await conversation_service.recent_history(
            db, conversation, settings.rewrite_history_messages
        )
    events = answer_events(
        db,
        widget.organization_id,
        conversation,
        question,
        history,
        assistant_service.persona(widget.assistant),
    )
    async for event in events:
        yield event


# ---------- M49: the visitor rates an answer ----------


async def visitor_answer(
    widget: Widget,
    db: DbSession,
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    visitor_id: str,
) -> Message:
    conversation = await visitor_conversation(widget, db, conversation_id, visitor_id)
    message = await conversation_service.get_answer(db, conversation, message_id)
    if message is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Answer not found")
    return message


@router.put(
    "/conversations/{conversation_id}/messages/{message_id}/feedback",
    response_model=FeedbackRead,
)
async def rate_visitor_answer(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    data: WidgetFeedbackCreate,
    widget: Widget,
    db: DbSession,
) -> Feedback:
    message = await visitor_answer(widget, db, conversation_id, message_id, data.visitor_id)
    feedback = await feedback_service.rate(db, message, data.rating, data.comment)
    await db.commit()
    return feedback


@router.delete(
    "/conversations/{conversation_id}/messages/{message_id}/feedback",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_visitor_rating(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    visitor_id: Annotated[VisitorId, Query()],
    widget: Widget,
    db: DbSession,
) -> Response:
    message = await visitor_answer(widget, db, conversation_id, message_id, visitor_id)
    await feedback_service.remove(db, message)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
