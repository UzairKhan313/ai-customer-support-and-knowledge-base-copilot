"""
The streamed answer, shared by the dashboard chat (M35) and the website widget (M46):
same events, same saving, same retrieval log.
"""

import logging
import uuid
from collections.abc import AsyncIterator, Sequence

from fastapi.sse import ServerSentEvent
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation
from app.rag.answer import AnswerResult, start_answer_stream
from app.rag.prompts import Persona
from app.retrieval.rewriter import HistoryMessage
from app.schemas.chat import CitationRead
from app.services import conversation_service, hallucination_check, retrieval_log_service
from app.services.llm import LLMError

logger = logging.getLogger(__name__)

UNAVAILABLE = "The assistant is unavailable right now, please try again in a minute"


async def log_retrieval(
    db: AsyncSession,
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


async def answer_events(
    db: AsyncSession,
    organization_id: uuid.UUID,
    conversation: Conversation,
    question: str,
    history: Sequence[HistoryMessage],
    persona: Persona,
) -> AsyncIterator[ServerSentEvent]:
    """
    Save the question, then stream the answer as Server-Sent Events:
      start     {conversation_id, user_message_id}
      token     {text}                      ← many times
      citations [{number, document_title, page_number, snippet, ...}]
      done      {message_id, content, provider, model, latency_ms, first_token_ms}
      error     {message}                   ← instead of citations/done if the LLM fails
    """
    user_message = await conversation_service.add_user_message(db, conversation, question)
    await db.commit()
    yield ServerSentEvent(
        event="start",
        data={"conversation_id": str(conversation.id), "user_message_id": str(user_message.id)},
    )

    try:
        # After "start" (the UI already shows the question sent): rewrite → search → rerank
        stream = await start_answer_stream(db, organization_id, question, history, persona=persona)
        async for piece in stream.pieces():
            yield ServerSentEvent(event="token", data={"text": piece})
    except LLMError:
        logger.exception("No LLM provider could answer")
        # Too late for an HTTP error code: the stream has started, so it's an event
        yield ServerSentEvent(event="error", data={"message": UNAVAILABLE})
        return

    result = stream.result()
    yield ServerSentEvent(
        event="citations",
        data=[CitationRead.model_validate(c).model_dump(mode="json") for c in result.citations],
    )
    assistant_message = await conversation_service.add_assistant_message(db, conversation, result)
    await log_retrieval(
        db,
        organization_id,
        result,
        conversation_id=conversation.id,
        message_id=assistant_message.id,
    )
    await db.commit()
    await hallucination_check.schedule(db, assistant_message, result)  # M57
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
