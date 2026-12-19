import logging
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.api.deps import CurrentOrg, CurrentUser
from app.api.v1.conversations import get_own_conversation
from app.api.v1.streaming import UNAVAILABLE, answer_events, log_retrieval
from app.core.config import settings
from app.core.database import DbSession
from app.models.assistant import Assistant
from app.models.conversation import Conversation
from app.rag.answer import AnswerResult, answer_question
from app.schemas.chat import AskRequest, AskResponse
from app.schemas.conversation import ChatRequest, ChatResponse, MessageRead
from app.services import assistant_service, conversation_service, hallucination_check
from app.services.llm import LLMError

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


async def resolve_assistant(
    db: DbSession,
    org: CurrentOrg,
    conversation: Conversation | None,
    requested_id: uuid.UUID | None,
) -> Assistant:
    """Who answers (M43); 404 if the requested assistant isn't one of this organization's."""
    assistant = await assistant_service.assistant_for_chat(
        db, org.organization.id, conversation=conversation, requested_id=requested_id
    )
    if assistant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Assistant not found")
    return assistant


@router.post("", response_model=ChatResponse)
async def chat(
    data: ChatRequest, org: CurrentOrg, user: CurrentUser, db: DbSession
) -> ChatResponse:
    """Ask inside a conversation (new one if no conversation_id): both messages are saved."""
    question = data.question.strip()
    history = []
    if data.conversation_id:
        conversation = await get_own_conversation(db, org, user, data.conversation_id)
        assistant = await resolve_assistant(db, org, conversation, None)
        history = await conversation_service.recent_history(
            db, conversation, settings.rewrite_history_messages
        )
    else:
        assistant = await resolve_assistant(db, org, None, data.assistant_id)
        conversation = await conversation_service.create_conversation(
            db, org.organization.id, user.id, title=question, assistant_id=assistant.id
        )
    # Save the question FIRST: if the LLM fails, the user still sees what they asked
    user_message = await conversation_service.add_user_message(db, conversation, question)
    await db.commit()

    try:
        # Full pipeline (M41); the user's own wording is what gets saved
        result = await answer_question(
            db,
            org.organization.id,
            question,
            history,
            persona=assistant_service.persona(assistant),
        )
    except LLMError:
        logger.exception("No LLM provider could answer")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=UNAVAILABLE) from None

    assistant_message = await conversation_service.add_assistant_message(db, conversation, result)
    await log_retrieval(
        db,
        org.organization.id,
        result,
        conversation_id=conversation.id,
        message_id=assistant_message.id,
    )
    await db.commit()
    await hallucination_check.schedule(db, assistant_message, result)  # M57
    await db.refresh(user_message)
    await db.refresh(assistant_message)
    return ChatResponse(
        conversation_id=conversation.id,
        user_message=MessageRead.model_validate(user_message),
        assistant_message=MessageRead.model_validate(assistant_message),
    )


async def chat_conversation(
    data: ChatRequest, org: CurrentOrg, user: CurrentUser, db: DbSession
) -> Conversation | None:
    """
    Checked BEFORE streaming starts: once the first event is sent, the response status is
    already 200, so a 404 raised inside the stream could never reach the client.
    """
    if data.conversation_id is None:
        return None  # a new conversation is created in the stream
    return await get_own_conversation(db, org, user, data.conversation_id)


async def chat_assistant(
    data: ChatRequest,
    org: CurrentOrg,
    db: DbSession,
    conversation: Annotated[Conversation | None, Depends(chat_conversation)],
) -> Assistant:
    """Also checked before streaming, for the same reason (404 for an unknown assistant)."""
    requested_id = data.assistant_id if conversation is None else None
    return await resolve_assistant(db, org, conversation, requested_id)


@router.post("/stream", response_class=EventSourceResponse)
async def chat_stream(
    data: ChatRequest,
    org: CurrentOrg,
    user: CurrentUser,
    db: DbSession,
    conversation: Annotated[Conversation | None, Depends(chat_conversation)],
    assistant: Annotated[Assistant, Depends(chat_assistant)],
) -> AsyncIterator[ServerSentEvent]:
    """Like POST /chat, but the answer arrives word by word (events: see answer_events)."""
    question = data.question.strip()
    history = []
    if conversation is None:
        conversation = await conversation_service.create_conversation(
            db, org.organization.id, user.id, title=question, assistant_id=assistant.id
        )
    else:
        history = await conversation_service.recent_history(
            db, conversation, settings.rewrite_history_messages
        )
    events = answer_events(
        db,
        org.organization.id,
        conversation,
        question,
        history,
        assistant_service.persona(assistant),
    )
    async for event in events:
        yield event


@router.post("/ask", response_model=AskResponse)
async def ask(data: AskRequest, org: CurrentOrg, db: DbSession) -> AnswerResult:
    """One-off question, nothing saved (quick tests, evaluation in M5x). Non-streaming."""
    assistant = await resolve_assistant(db, org, None, data.assistant_id)
    try:
        result = await answer_question(
            db,
            org.organization.id,
            data.question.strip(),
            persona=assistant_service.persona(assistant),
        )
    except LLMError:
        logger.exception("No LLM provider could answer")  # details in logs, not in the response
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=UNAVAILABLE) from None
    await log_retrieval(db, org.organization.id, result)  # no conversation: one-off question
    await db.commit()
    return result
