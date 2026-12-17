import asyncio
import json
import uuid

import pytest

from app.core.config import settings
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.retrieval.rewriter import HistoryMessage, clean_rewrite, format_history, rewrite_query
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.llm import LLMError, LLMResponse

CHAT = "/api/v1/chat"


class FakeLLM:
    """Replies in order; records every request so tests can look at the prompts."""

    def __init__(self, replies: list[str] | None = None, error: Exception | None = None):
        self.replies, self.error = list(replies or []), error
        self.requests: list[list[dict]] = []

    async def complete(self, messages, **options) -> LLMResponse:
        self.requests.append(messages)
        if self.error:
            raise self.error
        return LLMResponse(
            text=self.replies.pop(0),
            provider="fake",
            model="fake-model",
            prompt_tokens=10,
            completion_tokens=5,
            latency_ms=1,
        )

    async def stream(self, messages, *, on_start=None, **options):
        response = await self.complete(messages)
        if on_start:
            on_start(response.provider, response.model)
        yield response.text


@pytest.fixture(autouse=True)
def rewriting_on(monkeypatch):
    monkeypatch.setattr(settings, "rewrite_enabled", True)


HISTORY = [
    HistoryMessage("user", "Can I return my phone?"),
    HistoryMessage("assistant", "Yes, phones can be returned within 14 days [1]."),
]


def _rewrite(question, history, llm) -> str:
    return asyncio.run(rewrite_query(question, history, llm=llm))


# ---------- rewrite_query ----------


def test_follow_up_becomes_standalone():
    llm = FakeLLM(["What is the return policy for laptops?"])

    assert _rewrite("what about laptops?", HISTORY, llm) == (
        "What is the return policy for laptops?"
    )
    prompt = llm.requests[0][1]["content"]
    assert "Customer: Can I return my phone?" in prompt
    assert "Assistant: Yes, phones can be returned within 14 days." in prompt
    assert "Latest question: what about laptops?" in prompt


def test_first_message_is_not_rewritten():
    llm = FakeLLM()

    assert _rewrite("Can I return my phone?", [], llm) == "Can I return my phone?"
    assert llm.requests == []  # no LLM call at all


def test_rewriting_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(settings, "rewrite_enabled", False)
    llm = FakeLLM()

    assert _rewrite("what about laptops?", HISTORY, llm) == "what about laptops?"
    assert llm.requests == []


def test_only_recent_messages_are_sent(monkeypatch):
    monkeypatch.setattr(settings, "rewrite_history_messages", 2)
    history = [HistoryMessage("user", f"question {n}") for n in range(5)]
    llm = FakeLLM(["question 5 standalone"])

    _rewrite("question 5", history, llm)

    prompt = llm.requests[0][1]["content"]
    assert "question 2" not in prompt
    assert "Customer: question 3\nCustomer: question 4" in prompt


@pytest.mark.parametrize("error", [LLMError("all providers down")])
def test_llm_failure_keeps_the_original_question(error):
    assert _rewrite("what about laptops?", HISTORY, FakeLLM(error=error)) == "what about laptops?"


@pytest.mark.parametrize("reply", ["   ", "x" * 500])
def test_unusable_reply_keeps_the_original_question(reply):
    assert _rewrite("what about laptops?", HISTORY, FakeLLM([reply])) == "what about laptops?"


def test_clean_rewrite():
    assert clean_rewrite('"What about laptops?"') == "What about laptops?"
    assert clean_rewrite("Rewritten question: Laptop returns?\nBecause...") == "Laptop returns?"
    assert clean_rewrite("\n\n") == ""


def test_history_is_trimmed_and_citation_markers_removed():
    text = format_history([HistoryMessage("assistant", "Yes [1]【2】. " + "word " * 200)])

    assert text.startswith("Assistant: Yes. word")
    assert "[1]" not in text and "【2】" not in text
    assert len(text) < 520 and text.endswith("…")


# ---------- in the chat: a follow-up finds the right document ----------


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


STANDALONE = "What is the return policy for laptops?"
QUERY_VECTORS = {
    "Can I return my phone?": _axis(0),
    STANDALONE: _axis(1),
    "what about laptops?": _axis(2),  # alone, close to neither policy
}


class FakeEmbedder:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def aembed_query(self, query: str) -> list[float]:
        self.queries.append(query)
        return QUERY_VECTORS[query]


@pytest.fixture
def alice(client, auth_headers, run_in_db):
    headers = auth_headers("alice@test.com")
    org_id = uuid.UUID(client.get("/api/v1/orgs", headers=headers).json()[0]["id"])

    async def work(db):
        for title, content, vector in [
            ("Phone Returns", "Phones can be returned within 14 days.", _axis(0)),
            ("Laptop Returns", "Laptops can be returned within 30 days.", _axis(1)),
        ]:
            document = Document(
                organization_id=org_id,
                title=title,
                source_type=DocumentSourceType.TXT,
                status=DocumentStatus.READY,
                chunk_count=1,
            )
            db.add(document)
            await db.flush()
            db.add(
                DocumentChunk(
                    organization_id=org_id,
                    document_id=document.id,
                    chunk_index=0,
                    content=content,
                    token_count=8,
                    embedding=vector,
                )
            )
        await db.commit()

    run_in_db(work)
    return {**headers, "X-Organization-Id": str(org_id)}


@pytest.fixture
def fakes(monkeypatch):
    embedder = FakeEmbedder()
    # One fake for both LLM jobs: answer 1, rewrite, answer 2 (in that order)
    llm = FakeLLM(["Within 14 days [1].", STANDALONE, "Within 30 days [1]."])
    monkeypatch.setattr("app.retrieval.dense.get_embedding_service", lambda: embedder)
    monkeypatch.setattr("app.rag.answer.get_llm_service", lambda: llm)
    monkeypatch.setattr("app.retrieval.rewriter.get_llm_service", lambda: llm)
    return embedder, llm


def test_follow_up_retrieves_the_right_document(client, alice, fakes):
    embedder, llm = fakes
    first = client.post(CHAT, headers=alice, json={"question": "Can I return my phone?"}).json()

    second = client.post(
        CHAT,
        headers=alice,
        json={"question": "what about laptops?", "conversation_id": first["conversation_id"]},
    ).json()

    assert embedder.queries == ["Can I return my phone?", STANDALONE]  # 1st not rewritten
    assert second["assistant_message"]["citations"][0]["document_title"] == "Laptop Returns"
    assert second["user_message"]["content"] == "what about laptops?"  # user's own words saved
    rewrite_prompt = llm.requests[1][1]["content"]
    assert "Customer: Can I return my phone?\nAssistant: Within 14 days." in rewrite_prompt


def test_streamed_follow_up_retrieves_the_right_document(client, alice, fakes):
    embedder, _ = fakes
    first = client.post(CHAT, headers=alice, json={"question": "Can I return my phone?"}).json()

    with client.stream(
        "POST",
        f"{CHAT}/stream",
        headers=alice,
        json={"question": "what about laptops?", "conversation_id": first["conversation_id"]},
    ) as response:
        body = "".join(response.iter_text())

    assert embedder.queries[-1] == STANDALONE
    citations = next(
        line for line in body.split("\n\n") if line.startswith("event: citations")
    ).split("data: ", 1)[1]
    assert json.loads(citations)[0]["document_title"] == "Laptop Returns"