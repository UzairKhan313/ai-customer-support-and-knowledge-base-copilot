"""M33: question → retrieve chunks → ask the LLM with numbered sources → answer + citations."""

import re
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.prompts import NO_ANSWER, build_messages
from app.retrieval.dense import RetrievedChunk, dense_search
from app.services.embeddings import EmbeddingService
from app.services.llm import LLMService, get_llm_service

ANSWER_TOP_K = 5  # chunks given to the LLM: enough context, small prompt (free-tier token limits)
SNIPPET_CHARS = 300

_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")  # [1]  [2][3]  [1, 4]
# OpenAI-family models (gpt-oss) often cite as 【1】 or 【1†source】 despite the prompt
_LENTICULAR = re.compile(r"【(\d+(?:\s*,\s*\d+)*)(?:†[^】]*)?】")


@dataclass(frozen=True)
class Citation:
    number: int  # the [n] used in the answer text
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page_number: int | None
    heading: str | None
    snippet: str
    score: float


@dataclass(frozen=True)
class AnswerResult:
    answer: str
    citations: list[Citation]
    provider: str | None  # None when no LLM call was needed
    model: str | None
    latency_ms: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


def normalize_citations(answer: str) -> str:
    """'30 days【1】' → '30 days[1]': one citation style for parsing and for the UI."""
    return _LENTICULAR.sub(lambda match: f"[{match.group(1)}]", answer)


def cited_numbers(answer: str, source_count: int) -> list[int]:
    """Source numbers used in the answer, in order of first use. Invented numbers are dropped."""
    numbers: list[int] = []
    for group in _CITATION.findall(answer):
        for number in (int(part) for part in group.split(",")):
            if 1 <= number <= source_count and number not in numbers:
                numbers.append(number)
    return numbers


def _citation(number: int, chunk: RetrievedChunk) -> Citation:
    snippet = (
        chunk.content
        if len(chunk.content) <= SNIPPET_CHARS
        else chunk.content[:SNIPPET_CHARS] + "…"
    )
    return Citation(
        number=number,
        chunk_id=chunk.chunk_id,
        document_id=chunk.document_id,
        document_title=chunk.document_title,
        page_number=chunk.page_number,
        heading=chunk.heading,
        snippet=snippet,
        score=chunk.score,
    )


async def answer_question(
    db: AsyncSession,
    organization_id: uuid.UUID,
    question: str,
    *,
    top_k: int = ANSWER_TOP_K,
    llm: LLMService | None = None,
    embedder: EmbeddingService | None = None,
) -> AnswerResult:
    """Raises LLMError if no LLM provider can answer."""
    chunks = await dense_search(db, organization_id, question, top_k=top_k, embedder=embedder)
    # Free the DB connection BEFORE the slow LLM call (seconds): reads only, nothing to save
    await db.commit()

    if not chunks:
        # Empty knowledge base: no LLM call, no chance to make something up
        return AnswerResult(answer=NO_ANSWER, citations=[], provider=None, model=None)

    llm = llm or get_llm_service()
    response = await llm.complete(build_messages(question, chunks), temperature=0.1, max_tokens=800)
    answer = normalize_citations(response.text)

    if NO_ANSWER.rstrip(".").lower() in answer.lower():
        citations: list[Citation] = []  # "I don't know" cites nothing
    else:
        citations = [_citation(n, chunks[n - 1]) for n in cited_numbers(answer, len(chunks))]
    return AnswerResult(
        answer=answer,
        citations=citations,
        provider=response.provider,
        model=response.model,
        latency_ms=response.latency_ms,
        prompt_tokens=response.prompt_tokens,
        completion_tokens=response.completion_tokens,
    )
