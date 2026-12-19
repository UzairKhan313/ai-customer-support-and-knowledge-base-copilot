"""M57: the live hallucination check — queued after each answer, judged by the worker."""

import json
import uuid
from datetime import UTC, datetime

import pytest

from app.core.config import settings
from app.core.queue import QueueUnavailableError
from app.models.chunk import DocumentChunk
from app.models.conversation import (
    Conversation,
    ConversationChannel,
    FaithfulnessCheck,
    Message,
    MessageRole,
)
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.services import hallucination_check
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.llm import LLMError, LLMResponse
from tests.test_chat_stream import FakeStreamingLLM, parse_sse

CHAT = "/api/v1/chat"
STREAM = "/api/v1/chat/stream"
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


class FakeJudge:
    """The faithfulness judge: returns the given claims, or fails like a real LLM can."""

    def __init__(self, claims=None, *, reply: str | None = None, error: bool = False) -> None:
        self.claims, self.reply, self.error = claims, reply, error
        self.prompts: list[str] = []

    async def complete(self, messages, **options) -> LLMResponse:
        self.prompts.append(messages[-1]["content"])
        if self.error:
            raise LLMError("every provider is down")
        text = self.reply if self.reply is not None else json.dumps({"claims": self.claims})
        return LLMResponse(text, "fake", "judge", 10, 10, 5)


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
    """Make the next answer say `reply`."""
    monkeypatch.setattr("app.retrieval.pipeline.get_embedding_service", lambda: FakeEmbedder())

    def _use(reply: str) -> None:
        monkeypatch.setattr("app.rag.answer.get_llm_service", lambda: FakeLLM(reply))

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


def _checks(jobs: list[tuple]) -> list[tuple]:
    return [job for job in jobs if job[0] == "check_faithfulness_task"]


def _run_check(run_in_db, message_id: str, judge: FakeJudge, sources=(POLICY,)):
    """What the worker does with a queued check."""

    async def work(db):
        return await hallucination_check.check_message(
            db, uuid.UUID(message_id), list(sources), llm=judge
        )

    return run_in_db(work)


# ---------- queuing the check ----------


def test_an_answer_is_queued_for_checking(client, alice, answer_with, queued_jobs):
    answer_with("Within 30 days [1].")

    answer = _ask(client, alice)

    assert answer["faithfulness_check"] == "pending"
    # The job carries the answer's id and the source texts the LLM was given
    assert _checks(queued_jobs) == [("check_faithfulness_task", answer["id"], [POLICY])]


def test_streamed_answers_are_checked_too(client, alice, monkeypatch, queued_jobs):
    """The dashboard chat and the website widget both stream (M35/M46)."""
    monkeypatch.setattr("app.retrieval.pipeline.get_embedding_service", lambda: FakeEmbedder())
    llm = FakeStreamingLLM(["Within 30 days", "【1】", "."])
    monkeypatch.setattr("app.rag.answer.get_llm_service", lambda: llm)

    events = parse_sse(client.post(STREAM, headers=alice, json={"question": "Returns?"}).text)

    done = next(data for name, data in events if name == "done")
    assert _checks(queued_jobs) == [("check_faithfulness_task", done["message_id"], [POLICY])]


def test_i_dont_know_is_not_checked(client, alice, answer_with, queued_jobs):
    answer_with("I don't know based on the available documents.")

    answer = _ask(client, alice, "Do you ship to Mars?")

    assert answer["faithfulness_check"] is None
    assert _checks(queued_jobs) == []


def test_no_sources_no_check(client, auth_headers, answer_with, queued_jobs):
    bob = auth_headers("bob@test.com")
    bob["X-Organization-Id"] = client.get("/api/v1/orgs", headers=bob).json()[0]["id"]
    answer_with("never used: an empty knowledge base gets no LLM call")

    assert _ask(client, bob)["faithfulness_check"] is None
    assert _checks(queued_jobs) == []


def test_the_check_can_be_switched_off(client, alice, answer_with, queued_jobs, monkeypatch):
    monkeypatch.setattr(settings, "hallucination_check_enabled", False)
    answer_with("Within 30 days [1].")

    assert _ask(client, alice)["faithfulness_check"] is None
    assert _checks(queued_jobs) == []


def test_a_queue_outage_never_breaks_the_chat(client, alice, answer_with, monkeypatch):
    async def down(*args, **kwargs):
        raise QueueUnavailableError("Redis is down")

    monkeypatch.setattr("app.services.hallucination_check.enqueue", down)
    answer_with("Within 30 days [1].")

    answer = _ask(client, alice)

    assert answer["content"] == "Within 30 days [1]."
    assert _saved(client, alice, answer)["faithfulness_check"] is None  # unchecked, not stuck


# ---------- the worker's verdict ----------


def test_a_supported_answer_passes(client, alice, answer_with, run_in_db):
    answer_with("Within 30 days [1].")
    answer = _ask(client, alice)
    judge = FakeJudge([{"claim": "Returns are accepted within 30 days", "supported": True}])

    assert _run_check(run_in_db, answer["id"], judge) == FaithfulnessCheck.SUPPORTED

    saved = _saved(client, alice, answer)
    assert saved["faithfulness_check"] == "supported"
    assert saved["faithfulness_score"] == 1.0
    assert saved["unsupported_claims"] == []
    # The judge saw the sources and the answer
    assert POLICY in judge.prompts[0] and "Within 30 days" in judge.prompts[0]


def test_a_made_up_answer_is_flagged(client, alice, answer_with, run_in_db):
    """The PRD's "done when": a deliberately unsupported answer gets flagged."""
    answer_with("Within 30 days [1], and we also refund the shipping costs.")
    answer = _ask(client, alice)
    judge = FakeJudge(
        [
            {"claim": "Returns are accepted within 30 days", "supported": True},
            {"claim": "Shipping costs are refunded", "supported": False},
        ]
    )

    assert _run_check(run_in_db, answer["id"], judge) == FaithfulnessCheck.UNSUPPORTED

    saved = _saved(client, alice, answer)
    assert saved["faithfulness_check"] == "unsupported"
    assert saved["faithfulness_score"] == 0.5
    assert saved["unsupported_claims"] == ["Shipping costs are refunded"]


def test_the_flag_threshold_is_configurable(client, alice, answer_with, run_in_db, monkeypatch):
    monkeypatch.setattr(settings, "hallucination_flag_below", 0.5)
    answer_with("Within 30 days [1], and we refund shipping.")
    answer = _ask(client, alice)
    judge = FakeJudge(
        [
            {"claim": "30 days", "supported": True},
            {"claim": "Shipping refunded", "supported": False},
        ]
    )

    # Half supported is not below 0.5: allowed, but the doubtful claim is still recorded
    assert _run_check(run_in_db, answer["id"], judge) == FaithfulnessCheck.SUPPORTED
    assert _saved(client, alice, answer)["unsupported_claims"] == ["Shipping refunded"]


def test_an_answer_without_claims_passes(client, alice, answer_with, run_in_db):
    answer_with("Happy to help! What would you like to know?")
    answer = _ask(client, alice)

    assert _run_check(run_in_db, answer["id"], FakeJudge([])) == FaithfulnessCheck.SUPPORTED
    assert _saved(client, alice, answer)["faithfulness_score"] is None


@pytest.mark.parametrize(
    "judge", [FakeJudge(error=True), FakeJudge(reply="Looks fine to me!")], ids=["llm", "no-json"]
)
def test_a_failed_check_is_recorded(client, alice, answer_with, run_in_db, judge):
    answer_with("Within 30 days [1].")
    answer = _ask(client, alice)

    assert _run_check(run_in_db, answer["id"], judge) == FaithfulnessCheck.FAILED
    assert _saved(client, alice, answer)["faithfulness_check"] == "failed"


def test_each_answer_is_checked_once(client, alice, answer_with, run_in_db):
    answer_with("Within 30 days [1].")
    answer = _ask(client, alice)
    _run_check(run_in_db, answer["id"], FakeJudge([{"claim": "30 days", "supported": True}]))

    judge = FakeJudge([{"claim": "30 days", "supported": False}])
    assert _run_check(run_in_db, answer["id"], judge) is None  # already checked
    assert judge.prompts == []
    assert _run_check(run_in_db, str(uuid.uuid4()), judge) is None  # deleted meanwhile


# ---------- what the team sees ----------


def test_the_conversations_browser_counts_flagged_answers(client, alice, run_in_db):
    org_id = uuid.UUID(alice["X-Organization-Id"])
    when = datetime(2026, 12, 1, 10, tzinfo=UTC)

    async def work(db):
        conversation = Conversation(
            organization_id=org_id,
            channel=ConversationChannel.WIDGET,
            visitor_id="visitor_1",
            title="Returns?",
            last_message_at=when,
        )
        db.add(conversation)
        await db.flush()
        for check in [FaithfulnessCheck.UNSUPPORTED, FaithfulnessCheck.SUPPORTED, None]:
            db.add(
                Message(
                    conversation_id=conversation.id,
                    organization_id=org_id,
                    role=MessageRole.ASSISTANT,
                    content="An answer",
                    faithfulness_check=check,
                    unsupported_claims=["Shipping is free"] if check else None,
                )
            )
        await db.commit()
        return str(conversation.id)

    conversation_id = run_in_db(work)

    page = client.get("/api/v1/analytics/conversations", headers=alice).json()
    assert page["items"][0]["unsupported"] == 1
    detail = client.get(f"/api/v1/analytics/conversations/{conversation_id}", headers=alice)
    assert detail.json()["conversation"]["unsupported"] == 1
    flagged = [m for m in detail.json()["messages"] if m["faithfulness_check"] == "unsupported"]
    assert flagged[0]["unsupported_claims"] == ["Shipping is free"]
