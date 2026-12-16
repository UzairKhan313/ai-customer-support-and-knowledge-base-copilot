import logging

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentOrg, CurrentUser
from app.api.v1.conversations import get_own_conversation
from app.core.database import DbSession
from app.rag.answer import AnswerResult, answer_question
from app.schemas.chat import AskRequest, AskResponse
from app.schemas.conversation import ChatRequest, ChatResponse, MessageRead
from app.services import conversation_service
from app.services.llm import LLMError

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


_UNAVAILABLE = "The assistant is unavailable right now, please try again in a minute"


@router.post("", response_model=ChatResponse)
async def chat(
    data: ChatRequest, org: CurrentOrg, user: CurrentUser, db: DbSession
) -> ChatResponse:
    """Ask inside a conversation (new one if no conversation_id): both messages are saved."""
    question = data.question.strip()
    if data.conversation_id:
        conversation = await get_own_conversation(db, org, user, data.conversation_id)
    else:
        conversation = await conversation_service.create_conversation(
            db, org.organization.id, user.id, title=question
        )
    # Save the question FIRST: if the LLM fails, the user still sees what they asked
    user_message = await conversation_service.add_user_message(db, conversation, question)
    await db.commit()

    try:
        result = await answer_question(db, org.organization.id, question)
    except LLMError:
        logger.exception("No LLM provider could answer")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=_UNAVAILABLE) from None

    assistant_message = await conversation_service.add_assistant_message(db, conversation, result)
    await db.commit()
    await db.refresh(user_message)
    await db.refresh(assistant_message)
    return ChatResponse(
        conversation_id=conversation.id,
        user_message=MessageRead.model_validate(user_message),
        assistant_message=MessageRead.model_validate(assistant_message),
    )


@router.post("/ask", response_model=AskResponse)
async def ask(data: AskRequest, org: CurrentOrg, db: DbSession) -> AnswerResult:
    """One-off question, nothing saved (quick tests, evaluation in M5x). Non-streaming."""
    try:
        return await answer_question(db, org.organization.id, data.question.strip())
    except LLMError:
        logger.exception("No LLM provider could answer")  # details in logs, not in the response
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=_UNAVAILABLE) from None
