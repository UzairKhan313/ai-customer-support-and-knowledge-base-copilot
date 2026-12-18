"""
M50: spot answers that probably didn't help, so the company sees which questions its
knowledge base doesn't cover (listed by the analytics in M51/M52). An answer is flagged:

- no_answer       the assistant said "I don't know" (nothing relevant was found)
- low_confidence  it answered, but even its best source matched the question poorly
- thumbs_down     the person rated it 👎 (M49)

The first two are decided when the answer is saved; 👎 when it's pressed.
"""

from app.core.config import settings
from app.models.conversation import Message, UnansweredReason
from app.rag.answer import AnswerResult, is_no_answer


def reason_for_answer(result: AnswerResult) -> UnansweredReason | None:
    if is_no_answer(result.answer):
        return UnansweredReason.NO_ANSWER
    retrieval = result.retrieval
    # Reranker scores are relevance from 0 to 1, comparable between questions. Without the
    # reranker, scores are rank-based (RRF) and say nothing about how good the match is.
    if retrieval is not None and retrieval.config.use_rerank and retrieval.chunks:
        if retrieval.chunks[0].score < settings.unanswered_min_relevance:
            return UnansweredReason.LOW_CONFIDENCE
    return None


def flag(message: Message, reason: UnansweredReason | None) -> None:
    message.unanswered_reason = reason
    message.is_unanswered = reason is not None


def after_rating(message: Message, thumbs_down: bool) -> None:
    """
    👎 flags an answer that looked fine. Taking the 👎 back (or 👍) clears ONLY that flag:
    an "I don't know" stays a gap in the knowledge base whatever the rating.
    """
    if thumbs_down and not message.is_unanswered:
        flag(message, UnansweredReason.THUMBS_DOWN)
    elif not thumbs_down and message.unanswered_reason == UnansweredReason.THUMBS_DOWN:
        flag(message, None)
