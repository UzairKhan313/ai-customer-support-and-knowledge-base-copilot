import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.deps import CurrentOrg, CurrentUser
from app.core.database import DbSession
from app.models.conversation import Conversation, Message
from app.models.feedback import Feedback
from app.models.retrieval_log import RetrievalLog
from app.schemas.conversation import ConversationCreate, ConversationRead, MessageRead
from app.schemas.feedback import FeedbackCreate, FeedbackRead
from app.schemas.retrieval_log import RetrievalLogRead
from app.services import (
    assistant_service,
    conversation_service,
    feedback_service,
    retrieval_log_service,
)

router = APIRouter(tags=["conversations"])


async def get_own_conversation(
    db: DbSession, org: CurrentOrg, user: CurrentUser, conversation_id: uuid.UUID
) -> Conversation:
    conversation = await conversation_service.get_conversation(
        db, org.organization.id, user.id, conversation_id
    )
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conversation


@router.post("", response_model=ConversationRead, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    data: ConversationCreate, org: CurrentOrg, user: CurrentUser, db: DbSession
) -> Conversation:
    assistant = await assistant_service.assistant_for_chat(
        db, org.organization.id, requested_id=data.assistant_id
    )
    if assistant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assistant not found")
    conversation = await conversation_service.create_conversation(
        db, org.organization.id, user.id, data.title, assistant_id=assistant.id
    )
    await db.commit()
    await db.refresh(conversation)
    return conversation


@router.get("", response_model=list[ConversationRead])
async def list_conversations(
    org: CurrentOrg,
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Conversation]:
    return await conversation_service.list_conversations(
        db, org.organization.id, user.id, limit, offset
    )


@router.get("/{conversation_id}/messages", response_model=list[MessageRead])
async def list_messages(
    conversation_id: uuid.UUID, org: CurrentOrg, user: CurrentUser, db: DbSession
) -> list[Message]:
    conversation = await get_own_conversation(db, org, user, conversation_id)
    return await conversation_service.list_messages(db, conversation)


@router.get("/{conversation_id}/messages/{message_id}/retrieval", response_model=RetrievalLogRead)
async def get_retrieval_log(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    org: CurrentOrg,
    user: CurrentUser,
    db: DbSession,
) -> RetrievalLog:
    """What retrieval did for one answer: the Debug panel of the dashboard chat (M42)."""
    conversation = await get_own_conversation(db, org, user, conversation_id)
    log = await retrieval_log_service.get_for_message(db, conversation.id, message_id)
    if log is None:  # e.g. answers given before M42, or a user message's id
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No retrieval log")
    return log


async def get_own_answer(
    db: DbSession,
    org: CurrentOrg,
    user: CurrentUser,
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
) -> Message:
    conversation = await get_own_conversation(db, org, user, conversation_id)
    message = await conversation_service.get_answer(db, conversation, message_id)
    if message is None:  # not in this conversation, or a question (only answers are rated)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Answer not found")
    return message


@router.put("/{conversation_id}/messages/{message_id}/feedback", response_model=FeedbackRead)
async def rate_answer(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    data: FeedbackCreate,
    org: CurrentOrg,
    user: CurrentUser,
    db: DbSession,
) -> Feedback:
    """M49: thumbs up / down on an answer. Rating again replaces the earlier rating."""
    message = await get_own_answer(db, org, user, conversation_id, message_id)
    feedback = await feedback_service.rate(db, message, data.rating, data.comment)
    await db.commit()
    return feedback


@router.delete(
    "/{conversation_id}/messages/{message_id}/feedback", status_code=status.HTTP_204_NO_CONTENT
)
async def remove_rating(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    org: CurrentOrg,
    user: CurrentUser,
    db: DbSession,
) -> Response:
    message = await get_own_answer(db, org, user, conversation_id, message_id)
    await feedback_service.remove(db, message)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
