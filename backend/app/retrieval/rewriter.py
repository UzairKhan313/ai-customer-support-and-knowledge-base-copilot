"""
M40: turn a follow-up question into a STANDALONE one before searching.

In a conversation people write "what about laptops?" or "and how long does it take?".
Searched as-is, those words find nothing useful: the topic is in the earlier messages.
An LLM reads the last few messages and rewrites the follow-up into a question that makes
sense on its own: "What is the return policy for laptops?". That question is searched
AND answered (the answer prompt has no chat history, M33).

Skipped for the first message of a conversation (nothing to resolve) and never fatal:
if the LLM fails or returns something odd, the original question is used.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.config import settings
from app.services.llm import LLMError, LLMService, Message, get_llm_service

logger = logging.getLogger(__name__)

# Each earlier message is cut to this length: the topic is near the start, and long
# answers would make the rewrite call slower and more expensive for no gain
HISTORY_MESSAGE_CHARS = 500
MAX_REWRITE_CHARS = 400  # a longer "question" means the model answered instead of rewriting

REWRITE_PROMPT = """You rewrite follow-up questions for a document search engine.

Given a conversation and the customer's latest question, rewrite the latest question so \
that it can be understood WITHOUT the conversation: replace words like "it", "that", \
"they", "what about..." with the product, policy or topic they refer to.

Rules:
- Reply with the rewritten question only: one line, no quotes, no explanation.
- Do NOT answer the question.
- Keep names, product codes and numbers exactly as written.
- If the question already makes sense on its own, reply with it unchanged.
- Use the same language as the latest question."""


@dataclass(frozen=True)
class HistoryMessage:
    role: str  # "user" or "assistant"
    content: str


def format_history(history: Sequence[HistoryMessage]) -> str:
    lines = []
    for message in history:
        speaker = "Customer" if message.role == "user" else "Assistant"
        # Citation markers mean nothing without the sources: "days [1]." → "days."
        text = re.sub(r"\s*(\[\d+\]|【\d+】)", "", message.content)
        text = " ".join(text.split())
        if len(text) > HISTORY_MESSAGE_CHARS:
            text = text[:HISTORY_MESSAGE_CHARS].rsplit(" ", 1)[0] + "…"
        lines.append(f"{speaker}: {text}")
    return "\n".join(lines)


def build_rewrite_messages(question: str, history: Sequence[HistoryMessage]) -> list[Message]:
    return [
        {"role": "system", "content": REWRITE_PROMPT},
        {
            "role": "user",
            "content": f"Conversation:\n{format_history(history)}\n\n"
            f"Latest question: {question}\n\nRewritten question:",
        },
    ]


def clean_rewrite(text: str) -> str:
    """The model's reply → one plain line ("" if there is nothing usable)."""
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if not lines:
        return ""
    line = re.sub(r"^(rewritten|standalone)?\s*question\s*:\s*", "", lines[0], flags=re.I)
    return line.strip().strip("\"'“”‘’`").strip()


async def rewrite_query(
    question: str,
    history: Sequence[HistoryMessage],
    *,
    llm: LLMService | None = None,
) -> str:
    """
    A standalone version of `question`, or `question` itself if rewriting isn't needed.
    Whether to rewrite at all is the pipeline's decision (PipelineConfig.use_rewrite, M41).
    """
    if not history:
        return question  # first message: nothing to resolve, no LLM call

    recent = list(history)[-settings.rewrite_history_messages :]
    llm = llm or get_llm_service()
    try:
        # temperature 0: same input → same rewrite. max_tokens leaves room for gpt-oss's
        # short reasoning before the one-line reply.
        response = await llm.complete(
            build_rewrite_messages(question, recent), temperature=0, max_tokens=300
        )
    except LLMError:
        logger.warning("Query rewrite failed; searching with the original question")
        return question

    rewritten = clean_rewrite(response.text)
    if not rewritten or len(rewritten) > MAX_REWRITE_CHARS:
        logger.warning("Unusable query rewrite %r; using the original question", response.text)
        return question
    return rewritten
