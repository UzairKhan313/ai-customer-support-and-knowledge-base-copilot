"""
M57: the live hallucination check. After every answer a customer or team member gets,
the worker asks the LLM one question: "Is every claim of this answer supported by the
sources it was given?" (the faithfulness judge of M55). Answers with unsupported claims
are flagged, and the dashboard shows a warning with the claims the sources don't back.

It runs in the worker, AFTER the answer was sent: the person never waits for it, and a
failing check can never break a chat. It's a warning for the team, not a filter.

    answer saved ──► faithfulness_check = pending ──► job queued with the source texts
    worker: judge the claims ──► supported / unsupported (+ score, claims) / failed
"""

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.queue import QueueUnavailableError, enqueue
from app.evaluation.ragas_metrics import SOURCE_CHARS, JudgeError, faithfulness
from app.models.conversation import FaithfulnessCheck, Message
from app.rag.answer import AnswerResult, is_no_answer
from app.services.llm import LLMError, LLMService, get_llm_service

logger = logging.getLogger(__name__)


def source_texts(result: AnswerResult) -> list[str]:
    """
    The sources the LLM was given (all of them, not only the cited ones: an answer may
    use a source without citing it). Cut to what the judge reads: smaller jobs in Redis.
    """
    if result.retrieval is None:
        return []
    return [chunk.content[:SOURCE_CHARS] for chunk in result.retrieval.chunks]


def needs_check(result: AnswerResult) -> bool:
    """Nothing to check when it's switched off, the answer is "I don't know", or no sources."""
    return (
        settings.hallucination_check_enabled
        and not is_no_answer(result.answer)
        and bool(source_texts(result))
    )


def mark_pending(message: Message, result: AnswerResult) -> None:
    """Called when the answer is saved, so the UI knows a check is on its way."""
    if needs_check(result):
        message.faithfulness_check = FaithfulnessCheck.PENDING


async def schedule(db: AsyncSession, message: Message, result: AnswerResult) -> None:
    """
    Queue the check for a saved (and committed) answer. Never raises: if the queue is
    down, the answer simply stays unchecked.
    """
    if message.faithfulness_check != FaithfulnessCheck.PENDING:
        return
    try:
        await enqueue("check_faithfulness_task", str(message.id), source_texts(result))
    except Exception as exc:  # the answer was already given: a check is never worth a 500
        if not isinstance(exc, QueueUnavailableError):
            logger.exception("Could not queue the hallucination check")
        message.faithfulness_check = None
        await db.commit()


async def check_message(
    db: AsyncSession,
    message_id: uuid.UUID,
    sources: list[str],
    *,
    llm: LLMService | None = None,
) -> FaithfulnessCheck | None:
    """The worker's side: judge the answer, store the verdict. None if nothing to do."""
    message = await db.get(Message, message_id)
    if message is None or message.faithfulness_check != FaithfulnessCheck.PENDING:
        return None  # deleted meanwhile, or already checked

    try:
        result = await faithfulness(llm or get_llm_service(), message.content, sources)
    except (LLMError, JudgeError):
        logger.warning("Hallucination check failed for message %s", message_id, exc_info=True)
        message.faithfulness_check = FaithfulnessCheck.FAILED
        await db.commit()
        return message.faithfulness_check

    claims = result.details or []
    unsupported = [
        str(claim.get("claim", "")).strip()
        for claim in claims
        if claim.get("supported") is not True and str(claim.get("claim", "")).strip()
    ]
    message.faithfulness_score = result.score
    message.unsupported_claims = unsupported
    # No claims at all (e.g. "Hello! How can I help?") → nothing made up
    flagged = result.score is not None and result.score < settings.hallucination_flag_below
    message.faithfulness_check = (
        FaithfulnessCheck.UNSUPPORTED if flagged else FaithfulnessCheck.SUPPORTED
    )
    await db.commit()
    logger.info(
        "Hallucination check: message %s is %s (score %s)",
        message_id,
        message.faithfulness_check.value,
        result.score,
    )
    return message.faithfulness_check
