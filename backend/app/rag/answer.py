"""
M33: question → retrieve chunks → ask the LLM with numbered sources → answer + citations.
M41: retrieval is the full pipeline (rewrite → hybrid → rerank → context).
"""

import re
import time
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.prompts import NO_ANSWER, Persona, build_messages
from app.retrieval.dense import RetrievedChunk
from app.retrieval.pipeline import PipelineConfig, RetrievalResult, retrieve
from app.retrieval.rewriter import HistoryMessage
from app.services.embeddings import EmbeddingService
from app.services.llm import LLMService, get_llm_service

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
    # What was searched and found (M42 logs it); None for answers built without retrieval
    retrieval: RetrievalResult | None = None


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


async def retrieve_sources(
    db: AsyncSession,
    organization_id: uuid.UUID,
    question: str,
    history: Sequence[HistoryMessage] = (),
    *,
    config: PipelineConfig | None = None,
    llm: LLMService | None = None,
    embedder: EmbeddingService | None = None,
) -> RetrievalResult:
    retrieval = await retrieve(
        db, organization_id, question, history, config=config, llm=llm, embedder=embedder
    )
    # Free the DB connection BEFORE the slow LLM call (seconds): reads only, nothing to save
    await db.commit()
    return retrieval


def is_no_answer(answer: str) -> bool:
    """True for the fixed "I don't know" sentence (also inside a slightly longer reply)."""
    return NO_ANSWER.rstrip(".").lower() in answer.lower()


def finish_answer(raw_answer: str, chunks: list[RetrievedChunk]) -> tuple[str, list[Citation]]:
    """Clean the model's text and map its [n] markers back to the sources."""
    answer = normalize_citations(raw_answer).strip()
    if is_no_answer(answer):
        return answer, []  # "I don't know" cites nothing
    return answer, [_citation(n, chunks[n - 1]) for n in cited_numbers(answer, len(chunks))]


async def answer_question(
    db: AsyncSession,
    organization_id: uuid.UUID,
    question: str,
    history: Sequence[HistoryMessage] = (),
    *,
    persona: Persona | None = None,
    config: PipelineConfig | None = None,
    llm: LLMService | None = None,
    embedder: EmbeddingService | None = None,
) -> AnswerResult:
    """Whole answer at once. Raises LLMError if no LLM provider can answer."""
    retrieval = await retrieve_sources(
        db, organization_id, question, history, config=config, llm=llm, embedder=embedder
    )
    chunks = retrieval.chunks
    if not chunks:
        # Empty knowledge base: no LLM call, no chance to make something up
        return AnswerResult(
            answer=NO_ANSWER, citations=[], provider=None, model=None, retrieval=retrieval
        )

    llm = llm or get_llm_service()
    # The standalone question: a follow-up like "what about laptops?" means nothing alone
    messages = build_messages(retrieval.search_query, chunks, persona)
    response = await llm.complete(messages, temperature=0.1, max_tokens=800)
    answer, citations = finish_answer(response.text, chunks)
    return AnswerResult(
        answer=answer,
        citations=citations,
        provider=response.provider,
        model=response.model,
        latency_ms=response.latency_ms,
        prompt_tokens=response.prompt_tokens,
        completion_tokens=response.completion_tokens,
        retrieval=retrieval,
    )


class AnswerStream:
    """
    M35: the same answer, piece by piece.

        stream = await start_answer_stream(db, org_id, question)
        async for piece in stream.pieces():   # show each piece as it arrives
            ...
        result = stream.result()              # then: clean text + citations, to save

    Raises LLMError while iterating if no provider can answer.
    """

    def __init__(
        self,
        question: str,
        chunks: list[RetrievedChunk],
        llm: LLMService,
        retrieval: RetrievalResult | None = None,
        persona: Persona | None = None,
    ) -> None:
        self._question, self._chunks, self._llm = question, chunks, llm
        self._retrieval, self._persona = retrieval, persona
        self._parts: list[str] = []
        self._provider: str | None = None
        self._model: str | None = None
        self._started = time.perf_counter()
        self.first_token_ms: int | None = None  # how long the user waited for the first word

    def _on_start(self, provider: str, model: str) -> None:
        self._provider, self._model = provider, model

    def _elapsed_ms(self) -> int:
        return round((time.perf_counter() - self._started) * 1000)

    async def pieces(self) -> AsyncIterator[str]:
        if not self._chunks:
            self._parts.append(NO_ANSWER)
            yield NO_ANSWER  # no LLM call: same rule as answer_question
            return
        messages = build_messages(self._question, self._chunks, self._persona)
        async for piece in self._llm.stream(
            messages, temperature=0.1, max_tokens=800, on_start=self._on_start
        ):
            if self.first_token_ms is None:
                self.first_token_ms = self._elapsed_ms()
            self._parts.append(piece)
            yield piece

    def result(self) -> AnswerResult:
        answer, citations = finish_answer("".join(self._parts), self._chunks)
        return AnswerResult(
            answer=answer,
            citations=citations,
            provider=self._provider,
            model=self._model,
            latency_ms=self._elapsed_ms(),  # total time; streams report no token counts
            retrieval=self._retrieval,
        )


async def start_answer_stream(
    db: AsyncSession,
    organization_id: uuid.UUID,
    question: str,
    history: Sequence[HistoryMessage] = (),
    *,
    persona: Persona | None = None,
    config: PipelineConfig | None = None,
    llm: LLMService | None = None,
    embedder: EmbeddingService | None = None,
) -> AnswerStream:
    retrieval = await retrieve_sources(
        db, organization_id, question, history, config=config, llm=llm, embedder=embedder
    )
    return AnswerStream(
        retrieval.search_query, retrieval.chunks, llm or get_llm_service(), retrieval, persona
    )
