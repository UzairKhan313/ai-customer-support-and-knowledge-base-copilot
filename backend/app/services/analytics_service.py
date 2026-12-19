"""
M51: usage numbers for the analytics page (M52): how much the assistant is used, how often
it fails to answer (M50) and how people rate it (M49). Everything is computed by
PostgreSQL from the messages themselves, so there's nothing extra to keep in sync.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assistant import Assistant
from app.models.conversation import (
    Conversation,
    ConversationChannel,
    FaithfulnessCheck,
    Message,
    MessageRole,
    UnansweredReason,
)
from app.models.feedback import Feedback, FeedbackRating


@dataclass(frozen=True)
class Period:
    """Whole days from `start` to `end` (both included), in the viewer's time zone."""

    start: date
    end: date
    tz: str = "UTC"
    channel: ConversationChannel | None = None  # None = website and dashboard

    @property
    def starts_at(self) -> datetime:
        return datetime.combine(self.start, time.min, tzinfo=ZoneInfo(self.tz))

    @property
    def ends_before(self) -> datetime:
        return datetime.combine(self.end + timedelta(days=1), time.min, tzinfo=ZoneInfo(self.tz))

    def days(self) -> list[date]:
        return [self.start + timedelta(days=n) for n in range((self.end - self.start).days + 1)]


def _share(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def _messages_in(organization_id: uuid.UUID, period: Period, query: Select) -> Select:
    """Messages of this organization sent during the period (and channel, if chosen)."""
    query = query.join(Conversation, Conversation.id == Message.conversation_id).where(
        Message.organization_id == organization_id,
        Message.created_at >= period.starts_at,
        Message.created_at < period.ends_before,
    )
    if period.channel is not None:
        query = query.where(Conversation.channel == period.channel)
    return query


async def overview(db: AsyncSession, organization_id: uuid.UUID, period: Period) -> dict:
    is_answer = Message.role == MessageRole.ASSISTANT
    counts = (
        await db.execute(
            _messages_in(
                organization_id,
                period,
                select(
                    func.count().filter(Message.role == MessageRole.USER).label("questions"),
                    func.count().filter(is_answer).label("answers"),
                    func.count().filter(Message.is_unanswered).label("unanswered"),
                    *(
                        func.count().filter(Message.unanswered_reason == reason).label(reason)
                        for reason in UnansweredReason
                    ),
                    func.count(Feedback.id)
                    .filter(Feedback.rating == FeedbackRating.UP)
                    .label("up"),
                    func.count(Feedback.id)
                    .filter(Feedback.rating == FeedbackRating.DOWN)
                    .label("down"),
                    func.avg(Message.latency_ms).filter(is_answer).label("avg_answer_ms"),
                )
                .select_from(Message)
                .outerjoin(Feedback, Feedback.message_id == Message.id),
            )
        )
    ).one()

    conversations = select(func.count()).where(
        Conversation.organization_id == organization_id,
        Conversation.created_at >= period.starts_at,
        Conversation.created_at < period.ends_before,
    )
    if period.channel is not None:
        conversations = conversations.where(Conversation.channel == period.channel)

    rated = counts.up + counts.down
    return {
        "start": period.start,
        "end": period.end,
        "conversations": await db.scalar(conversations),
        "questions": counts.questions,
        "answers": counts.answers,
        "unanswered": counts.unanswered,
        "unanswered_by_reason": {
            reason.value: getattr(counts, reason) for reason in UnansweredReason
        },
        "unanswered_rate": _share(counts.unanswered, counts.answers),
        "ratings": {"up": counts.up, "down": counts.down},
        "feedback_rate": _share(rated, counts.answers),
        "positive_rate": _share(counts.up, rated),
        "avg_answer_ms": round(counts.avg_answer_ms) if counts.avg_answer_ms is not None else None,
    }


async def timeseries(db: AsyncSession, organization_id: uuid.UUID, period: Period) -> list[dict]:
    """Questions and unanswered answers per day; days without messages are 0, not missing."""
    # The day as the VIEWER sees it: 23:30 UTC is already tomorrow in Karachi
    day = func.date(func.timezone(period.tz, Message.created_at)).label("day")
    rows = await db.execute(
        _messages_in(
            organization_id,
            period,
            select(
                day,
                func.count().filter(Message.role == MessageRole.USER).label("questions"),
                func.count().filter(Message.is_unanswered).label("unanswered"),
            ).select_from(Message),
        ).group_by(day)
    )
    by_day = {row.day: row for row in rows}
    return [
        {
            "day": d,
            "questions": by_day[d].questions if d in by_day else 0,
            "unanswered": by_day[d].unanswered if d in by_day else 0,
        }
        for d in period.days()
    ]


def _question_before(answer: type[Message]) -> Select:
    """The question an answer replies to: the latest question before it in its conversation."""
    question = Message.__table__.alias("question")
    return (
        select(question.c.content)
        .where(
            question.c.conversation_id == answer.conversation_id,
            question.c.role == MessageRole.USER.value,
            question.c.created_at <= answer.created_at,
        )
        .order_by(question.c.created_at.desc(), question.c.id.desc())
        .limit(1)
        .correlate(Message)
        .scalar_subquery()
    )


async def unanswered_questions(
    db: AsyncSession,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    period: Period,
    *,
    reason: UnansweredReason | None,
    limit: int,
    offset: int,
) -> tuple[list[dict], int]:
    """Flagged answers, newest first: the knowledge base's gaps to fix."""
    base = _messages_in(
        organization_id,
        period,
        select(Message, Conversation, Feedback, _question_before(Message).label("question"))
        .select_from(Message)
        .outerjoin(Feedback, Feedback.message_id == Message.id),
    ).where(Message.is_unanswered)
    if reason is not None:
        base = base.where(Message.unanswered_reason == reason)

    total = await db.scalar(select(func.count()).select_from(base.order_by(None).subquery()))
    rows = await db.execute(
        base.order_by(Message.created_at.desc(), Message.id.desc()).limit(limit).offset(offset)
    )
    items = [
        {
            "message_id": message.id,
            "conversation_id": conversation.id,
            "channel": conversation.channel,
            "question": question,
            "answer": message.content,
            "reason": message.unanswered_reason,
            "rating": feedback.rating if feedback else None,
            "comment": feedback.comment if feedback else None,
            "created_at": message.created_at,
            "can_open": conversation.channel == ConversationChannel.WIDGET
            or conversation.user_id == user_id,
        }
        for message, conversation, feedback, question in rows
    ]
    return items, total or 0


# ---------- the conversations browser (website chats) ----------


def _summaries(organization_id: uuid.UUID) -> Select:
    """Website conversations: number of questions, unanswered and possibly made-up answers."""
    stats = (
        select(
            Message.conversation_id,
            func.count().filter(Message.role == MessageRole.USER).label("questions"),
            func.count().filter(Message.is_unanswered).label("unanswered"),
            func.count()
            .filter(Message.faithfulness_check == FaithfulnessCheck.UNSUPPORTED)
            .label("unsupported"),  # M57
        )
        .where(Message.organization_id == organization_id)
        .group_by(Message.conversation_id)
        .subquery()
    )
    return (
        select(
            Conversation,
            Assistant.name.label("assistant_name"),
            func.coalesce(stats.c.questions, 0).label("questions"),
            func.coalesce(stats.c.unanswered, 0).label("unanswered"),
            func.coalesce(stats.c.unsupported, 0).label("unsupported"),
        )
        .outerjoin(stats, stats.c.conversation_id == Conversation.id)
        .outerjoin(Assistant, Assistant.id == Conversation.assistant_id)
        .where(
            Conversation.organization_id == organization_id,
            # Dashboard chats are personal (team members testing): not browsable by others
            Conversation.channel == ConversationChannel.WIDGET,
        )
    )


def _summary(row) -> dict:
    conversation = row.Conversation
    return {
        "id": conversation.id,
        "title": conversation.title,
        "channel": conversation.channel,
        "assistant_name": row.assistant_name,
        "questions": row.questions,
        "unanswered": row.unanswered,
        "unsupported": row.unsupported,
        "created_at": conversation.created_at,
        "last_message_at": conversation.last_message_at,
    }


async def list_conversations(
    db: AsyncSession,
    organization_id: uuid.UUID,
    *,
    unanswered_only: bool,
    limit: int,
    offset: int,
) -> tuple[list[dict], int]:
    query = _summaries(organization_id)
    if unanswered_only:
        query = query.where(query.selected_columns.unanswered > 0)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = await db.execute(
        query.order_by(Conversation.last_message_at.desc(), Conversation.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [_summary(row) for row in rows], total or 0


async def get_conversation(
    db: AsyncSession, organization_id: uuid.UUID, conversation_id: uuid.UUID
) -> tuple[dict, list[Message]] | None:
    row = (
        await db.execute(
            _summaries(organization_id).where(and_(Conversation.id == conversation_id))
        )
    ).one_or_none()
    if row is None:
        return None
    messages = await db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at, Message.id)
    )
    return _summary(row), list(messages)
