import asyncio
import uuid

import pytest

from app.rag.answer import AnswerStream
from app.rag.prompts import NO_ANSWER
from app.retrieval.dense import RetrievedChunk
from app.services.llm import LLMError

CHUNKS = [
    RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="Return Policy",
        content="Items can be returned within 30 days for a full refund.",
        chunk_index=0,
        page_number=1,
        heading=None,
        score=0.7,
    )
]


class FakeStreamingLLM:
    def __init__(self, pieces: list[str], fail_after: int | None = None) -> None:
        self.pieces, self.fail_after = pieces, fail_after
        self.calls = 0

    async def stream(self, messages, *, temperature, max_tokens, on_start=None):
        self.calls += 1
        for index, piece in enumerate(self.pieces):
            if index == self.fail_after:
                raise LLMError("groq failed mid-answer")
            if index == 0 and on_start:
                on_start("fake", "fake-model")
            yield piece


def _run(stream: AnswerStream) -> list[str]:
    async def collect() -> list[str]:
        return [piece async for piece in stream.pieces()]

    return asyncio.run(collect())


def test_pieces_then_a_clean_result():
    llm = FakeStreamingLLM(["Within ", "30 days", "【1】", "."])
    stream = AnswerStream("Returns?", CHUNKS, llm)

    assert _run(stream) == ["Within ", "30 days", "【1】", "."]  # streamed as received
    result = stream.result()
    assert result.answer == "Within 30 days[1]."  # cleaned once complete
    assert [citation.number for citation in result.citations] == [1]
    assert (result.provider, result.model) == ("fake", "fake-model")
    assert result.latency_ms is not None and stream.first_token_ms is not None


def test_no_sources_means_no_llm_call():
    llm = FakeStreamingLLM(["should not be used"])
    stream = AnswerStream("Anything?", [], llm)

    assert _run(stream) == [NO_ANSWER]
    assert stream.result().citations == []
    assert llm.calls == 0


def test_failure_is_raised_while_iterating():
    stream = AnswerStream("Returns?", CHUNKS, FakeStreamingLLM(["Within ", "30"], fail_after=1))

    with pytest.raises(LLMError):
        _run(stream)
