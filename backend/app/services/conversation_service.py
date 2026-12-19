"""M34: chat history — conversations and their messages."""

import dataclasses
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation, ConversationChannel, Message, MessageRole
from app.rag.answer import AnswerResult
from app.retrieval.rewriter import HistoryMessage
from app.services import hallucination_check, unanswered

TITLE_MAX_CHARS = 80


def make_title(question: str) -> str:
    """First question → conversation title: one line, at most 80 characters, cut at a word."""
    title = " ".join(question.split())  # collapse newlines / repeated spaces
    if len(title) <= TITLE_MAX_CHARS:
        return title or "New conversation"
    return title[:TITLE_MAX_CHARS].rsplit(" ", 1)[0] + "…"


async def create_conversation(
    db: AsyncSession,
    organization_id: uuid.UUID,
    user_id: uuid.UUID | None,
    title: str | None = None,
    channel: ConversationChannel = ConversationChannel.DASHBOARD,
    assistant_id: uuid.UUID | None = None,
    visitor_id: str | None = None,
) -> Conversation:
    conversation = Conversation(
        organization_id=organization_id,
        user_id=user_id,
        channel=channel,
        assistant_id=assistant_id,
        visitor_id=visitor_id,
        title=make_title(title or ""),
    )
    db.add(conversation)
    await db.flush()  # id available, committed together with the first message
    return conversation


async def list_conversations(
    db: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID, limit: int, offset: int
) -> list[Conversation]:
    """The user's own dashboard conversations in this org, most recent activity first."""
    result = await db.execute(
        select(Conversation)
        .where(Conversation.organization_id == organization_id, Conversation.user_id == user_id)
        .order_by(Conversation.last_message_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all())


async def get_conversation(
    db: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> Conversation | None:
    # Org AND owner: someone else's conversation must look like it doesn't exist (404)
    result = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.organization_id == organization_id,
            Conversation.user_id == user_id,
        )
    )
    return result.scalar_one_or_none()


async def get_visitor_conversation(
    db: AsyncSession, assistant_id: uuid.UUID, visitor_id: str, conversation_id: uuid.UUID
) -> Conversation | None:
    """A widget conversation, only for the visitor who started it with this assistant (M46)."""
    result = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.assistant_id == assistant_id,
            Conversation.visitor_id == visitor_id,
            Conversation.channel == ConversationChannel.WIDGET,
        )
    )
    return result.scalar_one_or_none()


async def list_messages(db: AsyncSession, conversation: Conversation) -> list[Message]:
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at, Message.id)
    )
    return list(result.scalars().all())


async def get_answer(
    db: AsyncSession, conversation: Conversation, message_id: uuid.UUID
) -> Message | None:
    """An assistant message of this conversation: only answers can be rated (M49)."""
    result = await db.execute(
        select(Message).where(
            Message.id == message_id,
            Message.conversation_id == conversation.id,
            Message.role == MessageRole.ASSISTANT,
        )
    )
    return result.scalar_one_or_none()


async def recent_history(
    db: AsyncSession, conversation: Conversation, limit: int
) -> list[HistoryMessage]:
    """The last `limit` messages, oldest first: context for rewriting a follow-up (M40)."""
    result = await db.execute(
        select(Message.role, Message.content)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
    )
    return [
        HistoryMessage(role=role.value, content=content) for role, content in reversed(result.all())
    ]


async def add_user_message(db: AsyncSession, conversation: Conversation, question: str) -> Message:
    message = Message(
        conversation_id=conversation.id,
        organization_id=conversation.organization_id,
        role=MessageRole.USER,
        content=question,
        citations=[],
        feedback=None,  # known: a new message has no rating (no database lookup needed)
    )
    db.add(message)
    conversation.last_message_at = datetime.now(UTC)
    await db.flush()
    return message


async def add_assistant_message(
    db: AsyncSession, conversation: Conversation, result: AnswerResult
) -> Message:
    message = Message(
        conversation_id=conversation.id,
        organization_id=conversation.organization_id,
        role=MessageRole.ASSISTANT,
        content=result.answer,
        # JSON-safe snapshot (UUIDs as strings) of exactly what the user was shown
        citations=[
            {
                **dataclasses.asdict(citation),
                "chunk_id": str(citation.chunk_id),
                "document_id": str(citation.document_id),
            }
            for citation in result.citations
        ],
        provider=result.provider,
        model=result.model,
        latency_ms=result.latency_ms,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        feedback=None,
    )
    unanswered.flag(message, unanswered.reason_for_answer(result))  # M50
    hallucination_check.mark_pending(message, result)  # M57: checked by the worker
    db.add(message)
    conversation.last_message_at = datetime.now(UTC)
    await db.flush()
    return message
