"""M49: ratings of answers (thumbs up / down, with an optional comment on thumbs down)."""

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Message
from app.models.feedback import Feedback, FeedbackRating
from app.services import unanswered


async def rate(
    db: AsyncSession, message: Message, rating: FeedbackRating, comment: str | None
) -> Feedback:
    """
    Save the rating, or change it if the answer was already rated. "Insert, or update on
    conflict" is ONE statement, so two quick clicks can't create two rows (the unique
    message_id would make the second insert fail).
    """
    statement = (
        insert(Feedback)
        .values(
            organization_id=message.organization_id,
            message_id=message.id,
            rating=rating,
            comment=comment,
        )
        .on_conflict_do_update(
            index_elements=[Feedback.message_id],
            set_={"rating": rating, "comment": comment, "updated_at": func.now()},
        )
        .returning(Feedback)
    )
    # populate_existing: if this session already loaded the old rating, refresh it
    result = await db.scalars(statement, execution_options={"populate_existing": True})
    feedback = result.one()
    unanswered.after_rating(message, thumbs_down=rating == FeedbackRating.DOWN)  # M50
    return feedback


async def remove(db: AsyncSession, message: Message) -> None:
    """Pressing the same thumb again takes the rating back."""
    await db.execute(delete(Feedback).where(Feedback.message_id == message.id))
    unanswered.after_rating(message, thumbs_down=False)  # M50
