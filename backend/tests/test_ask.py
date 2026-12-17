import uuid

import pytest

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.rag.answer import answer_question
from app.rag.prompts import NO_ANSWER
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.llm import LLMError, LLMResponse

ASK = "/api/v1/chat/ask"


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


class FakeEmbedder:
    """Every query points along axis 0: chunks on axis 0 rank first."""

    async def aembed_query(self, query: str) -> list[float]:
        return _axis(0)


class FakeLLM:
    """Returns a fixed answer and remembers the messages it was sent."""

    def __init__(self, answer: str = "", error: Exception | None = None) -> None:
        self.answer, self.error = answer, error
        self.calls: list[list[dict]] = []

    async def complete(self, messages, **options) -> LLMResponse:
        self.calls.append(messages)
        if self.error:
            raise self.error
        return LLMResponse(
            text=self.answer,
            provider="fake",
            model="fake-model",
            prompt_tokens=100,
            completion_tokens=20,
            latency_ms=5,
        )


def _org_id(client, auth_headers, email: str = "alice@test.com") -> uuid.UUID:
    return uuid.UUID(client.get("/api/v1/orgs", headers=auth_headers(email)).json()[0]["id"])


def _add_policy(run_in_db, org_id: uuid.UUID) -> None:
    chunks = [
        ("Items can be returned within 30 days for a full refund.", _axis(0)),
        ("Shipping takes 3 to 5 business days.", _axis(1)),
    ]

    async def work(db):
        document = Document(
            organization_id=org_id,
            title="Return Policy",
            source_type=DocumentSourceType.TXT,
            status=DocumentStatus.READY,
            chunk_count=len(chunks),
        )
        db.add(document)
        await db.flush()
        for index, (content, vector) in enumerate(chunks):
            db.add(
                DocumentChunk(
                    organization_id=org_id,
                    document_id=document.id,
                    chunk_index=index,
                    content=content,
                    page_number=1,
                    token_count=10,
                    embedding=vector,
                )
            )
        await db.commit()

    run_in_db(work)


def _answer(run_in_db, org_id: uuid.UUID, question: str, llm: FakeLLM):
    async def work(db):
        return await answer_question(db, org_id, question, llm=llm, embedder=FakeEmbedder())

    return run_in_db(work)


def test_answer_with_citations(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_policy(run_in_db, org)
    llm = FakeLLM("You can return items within 30 days for a full refund [1].")

    result = _answer(run_in_db, org, "Can I return my order?", llm)

    assert result.answer.endswith("[1].")
    assert (result.provider, result.model) == ("fake", "fake-model")
    [citation] = result.citations
    assert citation.number == 1
    assert citation.document_title == "Return Policy"
    assert citation.snippet.startswith("Items can be returned")
    # The LLM really received the sources, best match first
    user_message = llm.calls[0][1]["content"]
    assert user_message.index("returned within 30 days") < user_message.index("Shipping takes")
    assert "Question: Can I return my order?" in user_message


def test_fullwidth_citations_are_parsed(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_policy(run_in_db, org)

    result = _answer(run_in_db, org, "Can I return it?", FakeLLM("Yes, within 30 days【1】."))

    assert result.answer == "Yes, within 30 days[1]."
    assert [citation.number for citation in result.citations] == [1]


def test_only_cited_sources_are_returned(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_policy(run_in_db, org)

    # No word in common with either chunk: the order is dense's, shipping is source [2]
    question = "How long until it arrives?"
    result = _answer(run_in_db, org, question, FakeLLM("It takes 3 to 5 days [2]."))

    assert [citation.number for citation in result.citations] == [2]
    assert result.citations[0].snippet.startswith("Shipping takes")


def test_i_dont_know_has_no_citations(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    _add_policy(run_in_db, org)

    result = _answer(run_in_db, org, "What is the CEO's name?", FakeLLM(NO_ANSWER))

    assert result.answer == NO_ANSWER
    assert result.citations == []


def test_empty_knowledge_base_skips_the_llm(client, auth_headers, run_in_db):
    org = _org_id(client, auth_headers)
    llm = FakeLLM("should not be called")

    result = _answer(run_in_db, org, "Anything?", llm)

    assert result.answer == NO_ANSWER
    assert result.provider is None
    assert llm.calls == []


# ---------- POST /chat/ask ----------


@pytest.fixture
def alice(client, auth_headers):
    headers = auth_headers("alice@test.com")
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


def test_ask_endpoint(client, alice, run_in_db, monkeypatch):
    _add_policy(run_in_db, uuid.UUID(alice["X-Organization-Id"]))
    monkeypatch.setattr("app.retrieval.pipeline.get_embedding_service", lambda: FakeEmbedder())
    llm = FakeLLM("Yes, within 30 days [1].")
    monkeypatch.setattr("app.rag.answer.get_llm_service", lambda: llm)

    response = client.post(ASK, headers=alice, json={"question": "Can I return it?"})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Yes, within 30 days [1]."
    assert body["citations"][0]["number"] == 1
    assert body["citations"][0]["document_title"] == "Return Policy"
    assert body["provider"] == "fake"


def test_ask_returns_503_when_no_llm_can_answer(client, alice, run_in_db, monkeypatch):
    _add_policy(run_in_db, uuid.UUID(alice["X-Organization-Id"]))
    monkeypatch.setattr("app.retrieval.pipeline.get_embedding_service", lambda: FakeEmbedder())
    failing = FakeLLM(error=LLMError("groq: 429 | gemini: 429"))
    monkeypatch.setattr("app.rag.answer.get_llm_service", lambda: failing)

    response = client.post(ASK, headers=alice, json={"question": "Can I return it?"})

    assert response.status_code == 503
    assert "429" not in response.json()["detail"]  # provider details stay in the logs


def test_ask_validates_the_question(client, alice):
    assert client.post(ASK, headers=alice, json={"question": ""}).status_code == 422
    assert client.post(ASK, headers=alice, json={"question": "x" * 2001}).status_code == 422
