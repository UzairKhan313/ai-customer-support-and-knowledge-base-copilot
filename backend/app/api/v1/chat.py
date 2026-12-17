import logging
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.api.deps import CurrentOrg, CurrentUser
from app.api.v1.conversations import get_own_conversation
from app.core.config import settings
from app.core.database import DbSession
from app.models.assistant import Assistant
from app.models.conversation import Conversation
from app.rag.answer import AnswerResult, answer_question, start_answer_stream
from app.schemas.chat import AskRequest, AskResponse, CitationRead
from app.schemas.conversation import ChatRequest, ChatResponse, MessageRead
from app.services import assistant_service, conversation_service, retrieval_log_service
from app.services.llm import LLMError

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


_UNAVAILABLE = "The assistant is unavailable right now, please try again in a minute"


async def log_retrieval(
    db: DbSession,
    organization_id: uuid.UUID,
    result: AnswerResult,
    *,
    conversation_id: uuid.UUID | None = None,
    message_id: uuid.UUID | None = None,
) -> None:
    """M42: one retrieval log per answer, committed together with the answer."""
    if result.retrieval is not None:
        await retrieval_log_service.record(
            db,
            organization_id,
            result.retrieval,
            conversation_id=conversation_id,
            message_id=message_id,
            answer_ms=result.latency_ms,
        )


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
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=_UNAVAILABLE) from None

    assistant_message = await conversation_service.add_assistant_message(db, conversation, result)
    await log_retrieval(
        db,
        org.organization.id,
        result,
        conversation_id=conversation.id,
        message_id=assistant_message.id,
    )
    await db.commit()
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
    """
    Like POST /chat, but the answer arrives word by word (Server-Sent Events):
      start     {conversation_id, user_message_id}
      token     {text}                      ← many times
      citations [{number, document_title, page_number, snippet, ...}]
      done      {message_id, content, provider, model, latency_ms, first_token_ms}
      error     {message}                   ← instead of citations/done if the LLM fails
    """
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
    user_message = await conversation_service.add_user_message(db, conversation, question)
    await db.commit()
    yield ServerSentEvent(
        event="start",
        data={"conversation_id": str(conversation.id), "user_message_id": str(user_message.id)},
    )

    try:
        # After "start" (the UI already shows the question sent): rewrite → search → rerank
        stream = await start_answer_stream(
            db,
            org.organization.id,
            question,
            history,
            persona=assistant_service.persona(assistant),
        )
        async for piece in stream.pieces():
            yield ServerSentEvent(event="token", data={"text": piece})
    except LLMError:
        logger.exception("No LLM provider could answer")
        # Too late for an HTTP error code: the stream has started, so it's an event
        yield ServerSentEvent(event="error", data={"message": _UNAVAILABLE})
        return

    result = stream.result()
    yield ServerSentEvent(
        event="citations",
        data=[CitationRead.model_validate(c).model_dump(mode="json") for c in result.citations],
    )
    assistant_message = await conversation_service.add_assistant_message(db, conversation, result)
    await log_retrieval(
        db,
        org.organization.id,
        result,
        conversation_id=conversation.id,
        message_id=assistant_message.id,
    )
    await db.commit()
    yield ServerSentEvent(
        event="done",
        data={
            "message_id": str(assistant_message.id),
            # The streamed text may contain 【1】: the client replaces it with this clean version
            "content": result.answer,
            "provider": result.provider,
            "model": result.model,
            "latency_ms": result.latency_ms,
            "first_token_ms": stream.first_token_ms,
        },
    )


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
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=_UNAVAILABLE) from None
    await log_retrieval(db, org.organization.id, result)  # no conversation: one-off question
    await db.commit()
    return result
