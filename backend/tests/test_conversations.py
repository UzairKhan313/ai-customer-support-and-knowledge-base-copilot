import uuid

import pytest

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.rag.prompts import NO_ANSWER
from app.services.conversation_service import make_title
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.llm import LLMError, LLMResponse

CHAT = "/api/v1/chat"
CONVERSATIONS = "/api/v1/conversations"


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


class FakeEmbedder:
    async def aembed_query(self, query: str) -> list[float]:
        return _axis(0)


class FakeLLM:
    def __init__(self, answers: list[str] | None = None, error: Exception | None = None):
        self.answers, self.error = list(answers or []), error

    async def complete(self, messages, **options) -> LLMResponse:
        if self.error:
            raise self.error
        return LLMResponse(
            text=self.answers.pop(0),
            provider="fake",
            model="fake-model",
            prompt_tokens=100,
            completion_tokens=20,
            latency_ms=42,
        )


def _headers(client, auth_headers, email: str) -> dict[str, str]:
    headers = auth_headers(email)
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


@pytest.fixture
def alice(client, auth_headers):
    return _headers(client, auth_headers, "alice@test.com")


@pytest.fixture
def use_llm(monkeypatch):
    """Fake embedder + LLM for the chat endpoint: use_llm(["answer 1", "answer 2"])."""
    monkeypatch.setattr("app.retrieval.pipeline.get_embedding_service", lambda: FakeEmbedder())

    def _use(answers: list[str] | None = None, error: Exception | None = None) -> FakeLLM:
        llm = FakeLLM(answers, error)
        monkeypatch.setattr("app.rag.answer.get_llm_service", lambda: llm)
        return llm

    return _use


def _add_policy(run_in_db, org_id: str) -> uuid.UUID:
    async def work(db):
        document = Document(
            organization_id=uuid.UUID(org_id),
            title="Return Policy",
            source_type=DocumentSourceType.TXT,
            status=DocumentStatus.READY,
            chunk_count=1,
        )
        db.add(document)
        await db.flush()
        db.add(
            DocumentChunk(
                organization_id=document.organization_id,
                document_id=document.id,
                chunk_index=0,
                content="Items can be returned within 30 days for a full refund.",
                page_number=1,
                token_count=12,
                embedding=_axis(0),
            )
        )
        await db.commit()
        return document.id

    return run_in_db(work)


# ---------- Titles ----------


def test_title_is_the_first_question_shortened():
    assert make_title("  Can I   return\nmy order? ") == "Can I return my order?"
    long_title = make_title("word " * 40)
    assert len(long_title) <= 81 and long_title.endswith("…")
    assert make_title("   ") == "New conversation"


# ---------- POST /chat ----------


def test_first_question_creates_a_conversation(client, alice, run_in_db, use_llm):
    _add_policy(run_in_db, alice["X-Organization-Id"])
    use_llm(["Yes, within 30 days [1]."])

    response = client.post(CHAT, headers=alice, json={"question": "Can I return my order?"})

    assert response.status_code == 200
    body = response.json()
    assert body["user_message"]["role"] == "user"
    assert body["user_message"]["content"] == "Can I return my order?"
    assistant = body["assistant_message"]
    assert assistant["role"] == "assistant"
    assert assistant["content"] == "Yes, within 30 days [1]."
    assert assistant["citations"][0]["document_title"] == "Return Policy"
    assert (assistant["provider"], assistant["latency_ms"]) == ("fake", 42)

    [conversation] = client.get(CONVERSATIONS, headers=alice).json()
    assert conversation["id"] == body["conversation_id"]
    assert conversation["title"] == "Can I return my order?"
    assert conversation["channel"] == "dashboard"


def test_history_is_saved_in_order(client, alice, run_in_db, use_llm):
    _add_policy(run_in_db, alice["X-Organization-Id"])
    use_llm(["Within 30 days [1].", NO_ANSWER])

    first = client.post(CHAT, headers=alice, json={"question": "Return window?"}).json()
    conversation_id = first["conversation_id"]
    client.post(
        CHAT,
        headers=alice,
        json={"question": "Who is the CEO?", "conversation_id": conversation_id},
    )

    messages = client.get(f"{CONVERSATIONS}/{conversation_id}/messages", headers=alice).json()
    assert [(m["role"], m["content"]) for m in messages] == [
        ("user", "Return window?"),
        ("assistant", "Within 30 days [1]."),
        ("user", "Who is the CEO?"),
        ("assistant", NO_ANSWER),
    ]
    assert messages[1]["citations"][0]["number"] == 1
    assert messages[3]["citations"] == []
    assert len(client.get(CONVERSATIONS, headers=alice).json()) == 1  # same conversation


def test_most_recent_conversation_comes_first(client, alice, run_in_db, use_llm):
    _add_policy(run_in_db, alice["X-Organization-Id"])
    use_llm(["A [1].", "B [1].", "C [1]."])

    older = client.post(CHAT, headers=alice, json={"question": "First topic"}).json()
    client.post(CHAT, headers=alice, json={"question": "Second topic"})
    # New activity in the OLDER conversation moves it back to the top
    client.post(
        CHAT, headers=alice, json={"question": "More?", "conversation_id": older["conversation_id"]}
    )

    titles = [c["title"] for c in client.get(CONVERSATIONS, headers=alice).json()]
    assert titles == ["First topic", "Second topic"]


def test_question_is_kept_when_the_llm_fails(client, alice, run_in_db, use_llm):
    _add_policy(run_in_db, alice["X-Organization-Id"])
    use_llm(error=LLMError("groq: 429 | gemini: 429"))

    response = client.post(CHAT, headers=alice, json={"question": "Return window?"})

    assert response.status_code == 503
    [conversation] = client.get(CONVERSATIONS, headers=alice).json()
    messages = client.get(f"{CONVERSATIONS}/{conversation['id']}/messages", headers=alice).json()
    assert [m["role"] for m in messages] == ["user"]


def test_citations_survive_deleting_the_document(client, alice, run_in_db, use_llm):
    document_id = _add_policy(run_in_db, alice["X-Organization-Id"])
    use_llm(["Within 30 days [1]."])
    conversation_id = client.post(CHAT, headers=alice, json={"question": "Returns?"}).json()[
        "conversation_id"
    ]

    assert client.delete(f"/api/v1/documents/{document_id}", headers=alice).status_code == 204

    messages = client.get(f"{CONVERSATIONS}/{conversation_id}/messages", headers=alice).json()
    citation = messages[1]["citations"][0]
    assert citation["document_title"] == "Return Policy"  # snapshot, not a link to the chunk
    assert citation["snippet"].startswith("Items can be returned")


# ---------- Conversations ----------


def test_create_empty_conversation(client, alice):
    response = client.post(CONVERSATIONS, headers=alice, json={"title": "Refund questions"})

    assert response.status_code == 201
    conversation = response.json()
    assert conversation["title"] == "Refund questions"
    assert client.get(f"{CONVERSATIONS}/{conversation['id']}/messages", headers=alice).json() == []


def test_conversations_are_private(client, auth_headers, alice, run_in_db, use_llm):
    _add_policy(run_in_db, alice["X-Organization-Id"])
    use_llm(["Within 30 days [1]."])
    conversation_id = client.post(CHAT, headers=alice, json={"question": "Returns?"}).json()[
        "conversation_id"
    ]
    bob = _headers(client, auth_headers, "bob@test.com")

    assert client.get(CONVERSATIONS, headers=bob).json() == []
    assert client.get(f"{CONVERSATIONS}/{conversation_id}/messages", headers=bob).status_code == 404
    # Bob can't add messages to Alice's conversation either
    response = client.post(
        CHAT, headers=bob, json={"question": "Hi", "conversation_id": conversation_id}
    )
    assert response.status_code == 404


def test_unknown_conversation_is_404(client, alice):
    url = f"{CONVERSATIONS}/{uuid.uuid4()}/messages"
    assert client.get(url, headers=alice).status_code == 404
