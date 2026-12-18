import uuid

import pytest

from app.core.config import settings
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.retrieval.reranker import RerankerService
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.llm import LLMResponse

CHAT = "/api/v1/chat"
CONVERSATIONS = "/api/v1/conversations"
POLICY = "Unused items can be returned within 30 days of delivery."


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


class FakeEmbedder:
    async def aembed_query(self, query: str) -> list[float]:
        return _axis(0)


class FakeLLM:
    def __init__(self, reply: str) -> None:
        self.reply = reply

    async def complete(self, messages, **options) -> LLMResponse:
        return LLMResponse(self.reply, "fake", "fake-model", 10, 5, 42)


class FakeCrossEncoder:
    """Returns the same raw score (logit) for every chunk."""

    def __init__(self, logit: float) -> None:
        self.logit = logit

    def rerank(self, query, documents, batch_size=32):
        return [self.logit for _ in documents]


@pytest.fixture
def alice(client, auth_headers, run_in_db):
    headers = auth_headers("alice@test.com")
    org_id = uuid.UUID(client.get("/api/v1/orgs", headers=headers).json()[0]["id"])

    async def work(db):
        document = Document(
            organization_id=org_id,
            title="Return Policy",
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
                content=POLICY,
                page_number=1,
                token_count=10,
                embedding=_axis(0),
            )
        )
        await db.commit()

    run_in_db(work)
    return {**headers, "X-Organization-Id": str(org_id)}


@pytest.fixture
def answer_with(monkeypatch):
    """Make the next answer say `reply`; with `logit`, the reranker is on and scores so."""
    monkeypatch.setattr("app.retrieval.pipeline.get_embedding_service", lambda: FakeEmbedder())

    def _use(reply: str, logit: float | None = None) -> None:
        monkeypatch.setattr("app.rag.answer.get_llm_service", lambda: FakeLLM(reply))
        if logit is not None:
            monkeypatch.setattr(settings, "rerank_enabled", True)
            monkeypatch.setattr(
                "app.retrieval.pipeline.get_reranker_service",
                lambda: RerankerService("fake", model=FakeCrossEncoder(logit)),
            )

    return _use


def _ask(client, headers, question: str = "Can I return it?") -> dict:
    response = client.post(CHAT, headers=headers, json={"question": question})
    assert response.status_code == 200
    data = response.json()
    return {"conversation": data["conversation_id"], **data["assistant_message"]}


def _saved(client, headers, answer: dict) -> dict:
    messages = client.get(
        f"{CONVERSATIONS}/{answer['conversation']}/messages", headers=headers
    ).json()
    return next(message for message in messages if message["id"] == answer["id"])


def _rate(client, headers, answer: dict, rating: str | None) -> None:
    url = f"{CONVERSATIONS}/{answer['conversation']}/messages/{answer['id']}/feedback"
    if rating is None:
        assert client.delete(url, headers=headers).status_code == 204
    else:
        assert client.put(url, headers=headers, json={"rating": rating}).status_code == 200


def test_a_good_answer_is_not_flagged(client, alice, answer_with):
    answer_with("Within 30 days [1].")

    answer = _ask(client, alice)

    assert answer["is_unanswered"] is False and answer["unanswered_reason"] is None


def test_i_dont_know_is_flagged(client, alice, answer_with):
    answer_with("I don't know based on the available documents.")

    answer = _ask(client, alice, "Do you ship to Mars?")

    assert answer["is_unanswered"] is True
    assert _saved(client, alice, answer)["unanswered_reason"] == "no_answer"


def test_an_empty_knowledge_base_is_flagged(client, auth_headers, answer_with):
    bob = auth_headers("bob@test.com")
    bob["X-Organization-Id"] = client.get("/api/v1/orgs", headers=bob).json()[0]["id"]
    answer_with("never used: no sources, no LLM call")

    assert _ask(client, bob)["unanswered_reason"] == "no_answer"


def test_a_weakly_sourced_answer_is_flagged(client, alice, answer_with):
    answer_with("Within 30 days [1].", logit=-6.0)  # relevance ≈ 0.002

    assert _ask(client, alice)["unanswered_reason"] == "low_confidence"


def test_a_well_sourced_answer_is_not_flagged(client, alice, answer_with):
    answer_with("Within 30 days [1].", logit=4.0)  # relevance ≈ 0.98

    assert _ask(client, alice)["is_unanswered"] is False


def test_thumbs_down_flags_the_answer_and_taking_it_back_clears_it(client, alice, answer_with):
    answer_with("Within 30 days [1].")
    answer = _ask(client, alice)

    _rate(client, alice, answer, "down")
    assert _saved(client, alice, answer)["unanswered_reason"] == "thumbs_down"

    _rate(client, alice, answer, "up")  # changed their mind
    assert _saved(client, alice, answer)["is_unanswered"] is False

    _rate(client, alice, answer, "down")
    _rate(client, alice, answer, None)  # took the rating back
    assert _saved(client, alice, answer)["is_unanswered"] is False


def test_rating_never_hides_a_real_gap(client, alice, answer_with):
    answer_with("I don't know based on the available documents.")
    answer = _ask(client, alice, "Do you ship to Mars?")

    _rate(client, alice, answer, "down")
    assert _saved(client, alice, answer)["unanswered_reason"] == "no_answer"  # kept

    _rate(client, alice, answer, "up")
    assert _saved(client, alice, answer)["unanswered_reason"] == "no_answer"  # still a gap
