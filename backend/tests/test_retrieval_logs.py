import json
import uuid

import pytest

from app.core.config import settings
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.models.membership import MemberRole
from app.models.retrieval_log import RetrievalLog
from app.retrieval.reranker import RerankerService
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.llm import LLMResponse

CHAT = "/api/v1/chat"
CONVERSATIONS = "/api/v1/conversations"


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


PHONES = "Phones can be returned within 14 days."
LAPTOPS = "Laptops can be returned within 30 days."
STANDALONE = "What is the return policy for laptops?"


class FakeEmbedder:
    async def aembed_query(self, query: str) -> list[float]:
        return _axis(1) if "laptop" in query.lower() else _axis(0)


class FakeLLM:
    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)

    async def complete(self, messages, **options) -> LLMResponse:
        return LLMResponse(self.replies.pop(0), "fake", "fake-model", 10, 5, 42)

    async def stream(self, messages, *, on_start=None, **options):
        if on_start:
            on_start("fake", "fake-model")
        yield self.replies.pop(0)


class FakeCrossEncoder:
    """Prefers the laptop chunk, whatever the search order."""

    def rerank(self, query, documents, batch_size=32):
        return [4.0 if text.startswith("Laptops") else -4.0 for text in documents]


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
            chunk_count=2,
        )
        db.add(document)
        await db.flush()
        for index, (content, vector) in enumerate([(PHONES, _axis(0)), (LAPTOPS, _axis(1))]):
            db.add(
                DocumentChunk(
                    organization_id=org_id,
                    document_id=document.id,
                    chunk_index=index,
                    content=content,
                    page_number=index + 1,
                    token_count=8,
                    embedding=vector,
                )
            )
        await db.commit()

    run_in_db(work)
    return {**headers, "X-Organization-Id": str(org_id)}


@pytest.fixture
def use_llm(monkeypatch):
    monkeypatch.setattr("app.retrieval.pipeline.get_embedding_service", lambda: FakeEmbedder())

    def _use(replies: list[str]) -> FakeLLM:
        llm = FakeLLM(replies)
        monkeypatch.setattr("app.rag.answer.get_llm_service", lambda: llm)
        monkeypatch.setattr("app.retrieval.rewriter.get_llm_service", lambda: llm)
        return llm

    return _use


def _ask(client, headers, question: str, conversation_id: str | None = None) -> dict:
    body = {"question": question, "conversation_id": conversation_id}
    response = client.post(CHAT, headers=headers, json=body)
    assert response.status_code == 200
    return response.json()


def _log(client, headers, answer: dict) -> dict:
    conversation_id = answer["conversation_id"]
    message_id = answer["assistant_message"]["id"]
    response = client.get(
        f"{CONVERSATIONS}/{conversation_id}/messages/{message_id}/retrieval", headers=headers
    )
    assert response.status_code == 200
    return response.json()


def test_every_answer_has_a_retrieval_log(client, alice, use_llm):
    use_llm(["Within 14 days [1]."])

    log = _log(client, alice, _ask(client, alice, "Can I return my phone?"))

    assert log["question"] == log["search_query"] == "Can I return my phone?"
    assert log["rewritten"] is False
    assert log["results"][0]["snippet"] == PHONES
    assert log["results"][0]["rank"] == 1
    assert log["results"][0]["document_title"] == "Return Policy"
    assert log["results"][0]["page_number"] == 1
    assert set(log["timings_ms"]) == {"search"}  # first message, reranking off in tests
    assert log["answer_ms"] == 42
    assert log["config"]["use_rerank"] is False and log["config"]["top_k"] == 5


def test_log_shows_the_rewritten_follow_up(client, alice, use_llm, monkeypatch):
    monkeypatch.setattr(settings, "rewrite_enabled", True)
    use_llm(["Within 14 days [1].", STANDALONE, "Within 30 days [1]."])
    first = _ask(client, alice, "Can I return my phone?")

    second = _ask(client, alice, "what about laptops?", first["conversation_id"])

    log = _log(client, alice, second)
    assert log["question"] == "what about laptops?"
    assert log["search_query"] == STANDALONE
    assert log["rewritten"] is True
    assert "rewrite" in log["timings_ms"]
    assert log["results"][0]["snippet"] == LAPTOPS


def test_log_shows_what_the_reranker_moved(client, alice, use_llm, monkeypatch):
    monkeypatch.setattr(settings, "rerank_enabled", True)
    monkeypatch.setattr(
        "app.retrieval.pipeline.get_reranker_service",
        lambda: RerankerService("fake", model=FakeCrossEncoder()),
    )
    use_llm(["Within 30 days [1]."])

    log = _log(client, alice, _ask(client, alice, "Can I return it?"))

    assert [c["snippet"] for c in log["candidates"]] == [PHONES, LAPTOPS]  # search order
    assert log["results"][0]["snippet"] == LAPTOPS  # reranked to the top...
    assert log["results"][0]["search_rank"] == 2  # ...from 2nd place
    assert 0 < log["results"][0]["score"] <= 1
    assert set(log["timings_ms"]) == {"search", "rerank"}


def test_streamed_answers_are_logged_too(client, alice, use_llm):
    use_llm(["Within 14 days [1]."])

    with client.stream("POST", f"{CHAT}/stream", headers=alice, json={"question": "Phone?"}) as r:
        events = "".join(r.iter_text()).split("\n\n")
    start = json.loads(next(e for e in events if e.startswith("event: start")).split("data: ")[1])
    done = json.loads(next(e for e in events if e.startswith("event: done")).split("data: ")[1])

    answer = {
        "conversation_id": start["conversation_id"],
        "assistant_message": {"id": done["message_id"]},
    }
    assert _log(client, alice, answer)["question"] == "Phone?"


def test_empty_knowledge_base_is_logged_with_no_results(client, auth_headers, use_llm):
    headers = auth_headers("bob@test.com")
    headers["X-Organization-Id"] = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    use_llm([])  # the LLM is never called

    log = _log(client, headers, _ask(client, headers, "Anything?"))

    assert log["results"] == [] and log["candidates"] == []
    assert log["answer_ms"] is None


def test_one_off_questions_are_logged_without_a_conversation(client, alice, use_llm, run_in_db):
    use_llm(["Within 14 days [1]."])

    assert (
        client.post(f"{CHAT}/ask", headers=alice, json={"question": "Phones?"}).status_code == 200
    )

    async def work(db):
        return (await db.execute(RetrievalLog.__table__.select())).all()

    [row] = run_in_db(work)
    assert row.conversation_id is None and row.message_id is None
    assert row.question == "Phones?"


def test_only_the_conversation_owner_sees_the_log(client, alice, auth_headers, add_member, use_llm):
    use_llm(["Within 14 days [1]."])
    answer = _ask(client, alice, "Can I return my phone?")
    bob = {**auth_headers("bob@test.com"), "X-Organization-Id": alice["X-Organization-Id"]}
    add_member("bob@test.com", alice["X-Organization-Id"], MemberRole.MEMBER)  # same org

    url = (
        f"{CONVERSATIONS}/{answer['conversation_id']}"
        f"/messages/{answer['assistant_message']['id']}/retrieval"
    )
    assert client.get(url, headers=bob).status_code == 404


def test_user_messages_have_no_log(client, alice, use_llm):
    use_llm(["Within 14 days [1]."])
    answer = _ask(client, alice, "Can I return my phone?")

    url = (
        f"{CONVERSATIONS}/{answer['conversation_id']}"
        f"/messages/{answer['user_message']['id']}/retrieval"
    )
    assert client.get(url, headers=alice).status_code == 404
