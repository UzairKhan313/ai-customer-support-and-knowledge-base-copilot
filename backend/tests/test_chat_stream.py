import json
import uuid

import pytest

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.rag.prompts import NO_ANSWER
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.llm import LLMError

STREAM = "/api/v1/chat/stream"
CONVERSATIONS = "/api/v1/conversations"


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


class FakeEmbedder:
    async def aembed_query(self, query: str) -> list[float]:
        return _axis(0)


class FakeStreamingLLM:
    def __init__(self, pieces: list[str], error: Exception | None = None) -> None:
        self.pieces, self.error = pieces, error

    async def stream(self, messages, *, temperature, max_tokens, on_start=None):
        if self.error:
            raise self.error
        if on_start:
            on_start("fake", "fake-model")
        for piece in self.pieces:
            yield piece


def parse_sse(body: str) -> list[tuple[str, object]]:
    """'event: token\\ndata: {...}\\n\\n' blocks → [("token", {...}), ...] (comments skipped)."""
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in block.splitlines() if not line.startswith(":")
        )
        if "event" in fields:
            events.append((fields["event"], json.loads(fields["data"])))
    return events


@pytest.fixture
def alice(client, auth_headers):
    headers = auth_headers("alice@test.com")
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


@pytest.fixture
def use_llm(monkeypatch):
    monkeypatch.setattr("app.retrieval.pipeline.get_embedding_service", lambda: FakeEmbedder())

    def _use(pieces: list[str], error: Exception | None = None) -> None:
        llm = FakeStreamingLLM(pieces, error)
        monkeypatch.setattr("app.rag.answer.get_llm_service", lambda: llm)

    return _use


def _add_policy(run_in_db, org_id: str) -> None:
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

    run_in_db(work)


def test_stream_sends_tokens_then_citations_then_done(client, alice, run_in_db, use_llm):
    _add_policy(run_in_db, alice["X-Organization-Id"])
    use_llm(["Within ", "30 days", "【1】", "."])

    response = client.post(STREAM, headers=alice, json={"question": "Can I return it?"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(response.text)
    names = [name for name, _ in events]
    assert names == ["start", "token", "token", "token", "token", "citations", "done"]
    assert "".join(data["text"] for name, data in events if name == "token") == (
        "Within 30 days【1】."
    )
    citations = events[-2][1]
    assert citations[0]["number"] == 1
    assert citations[0]["document_title"] == "Return Policy"
    done = events[-1][1]
    assert done["content"] == "Within 30 days[1]."  # cleaned final text
    assert done["provider"] == "fake"


def test_streamed_answer_is_saved(client, alice, run_in_db, use_llm):
    _add_policy(run_in_db, alice["X-Organization-Id"])
    use_llm(["Within 30 days [1]."])

    events = parse_sse(client.post(STREAM, headers=alice, json={"question": "Returns?"}).text)
    start, done = events[0][1], events[-1][1]

    url = f"{CONVERSATIONS}/{start['conversation_id']}/messages"
    messages = client.get(url, headers=alice).json()
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["id"] == start["user_message_id"]
    assert messages[1]["id"] == done["message_id"]
    assert messages[1]["content"] == "Within 30 days [1]."
    assert messages[1]["citations"][0]["number"] == 1


def test_stream_continues_a_conversation(client, alice, run_in_db, use_llm):
    _add_policy(run_in_db, alice["X-Organization-Id"])
    use_llm(["Within 30 days [1]."])
    first = parse_sse(client.post(STREAM, headers=alice, json={"question": "Returns?"}).text)
    conversation_id = first[0][1]["conversation_id"]

    second = parse_sse(
        client.post(
            STREAM,
            headers=alice,
            json={"question": "And refunds?", "conversation_id": conversation_id},
        ).text
    )

    assert second[0][1]["conversation_id"] == conversation_id
    messages = client.get(f"{CONVERSATIONS}/{conversation_id}/messages", headers=alice).json()
    assert len(messages) == 4


def test_unknown_conversation_is_rejected_before_streaming(client, alice):
    response = client.post(
        STREAM, headers=alice, json={"question": "Hi", "conversation_id": str(uuid.uuid4())}
    )

    assert response.status_code == 404  # a real HTTP error, not an event


def test_llm_failure_becomes_an_error_event(client, alice, run_in_db, use_llm):
    _add_policy(run_in_db, alice["X-Organization-Id"])
    use_llm([], error=LLMError("groq: 429 | gemini: 429"))

    events = parse_sse(client.post(STREAM, headers=alice, json={"question": "Returns?"}).text)

    assert [name for name, _ in events] == ["start", "error"]
    assert "429" not in events[1][1]["message"]
    url = f"{CONVERSATIONS}/{events[0][1]['conversation_id']}/messages"
    assert [m["role"] for m in client.get(url, headers=alice).json()] == ["user"]


def test_empty_knowledge_base_streams_i_dont_know(client, alice, use_llm):
    use_llm(["should not be used"])

    events = parse_sse(client.post(STREAM, headers=alice, json={"question": "Anything?"}).text)

    assert events[1] == ("token", {"text": NO_ANSWER})
    assert events[-2] == ("citations", [])
    assert events[-1][1]["content"] == NO_ANSWER


def test_stream_validates_the_question(client, alice):
    assert client.post(STREAM, headers=alice, json={"question": ""}).status_code == 422
