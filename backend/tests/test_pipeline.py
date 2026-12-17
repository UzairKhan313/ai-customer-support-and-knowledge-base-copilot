import uuid

import pytest

from app.core.config import settings
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.retrieval.dense import RetrievedChunk
from app.retrieval.pipeline import PipelineConfig, build_context, retrieve
from app.retrieval.reranker import RerankerService
from app.retrieval.rewriter import HistoryMessage
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.llm import LLMResponse

CHAT = "/api/v1/chat"


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


# Each stage prefers a different chunk, so the top result shows which stages ran:
# dense alone → GENERAL (closest vector) · + keyword → RECALL (has "XR-9000" AND
# "replacement") · + reranker → SPEC (the fake cross-encoder's favourite)
GENERAL = "Every product comes with a warranty. Keep your receipt for claims."
SPEC = "The XR-9000 has a 24 month warranty."
RECALL = "Recall notice: XR-9000 units made in 2025 get a free replacement."
QUESTION = "XR-9000 replacement?"


class FakeEmbedder:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def aembed_query(self, query: str) -> list[float]:
        self.queries.append(query)
        return _axis(0)


class FakeCrossEncoder:
    def rerank(self, query, documents, batch_size=32):
        return [5.0 if text.startswith("The XR-9000") else -5.0 for text in documents]


class FakeLLM:
    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.requests: list[list[dict]] = []

    async def complete(self, messages, **options) -> LLMResponse:
        self.requests.append(messages)
        return LLMResponse(self.replies.pop(0), "fake", "fake-model", 10, 5, 1)


@pytest.fixture
def org(client, auth_headers, run_in_db) -> uuid.UUID:
    org_id = uuid.UUID(
        client.get("/api/v1/orgs", headers=auth_headers("alice@test.com")).json()[0]["id"]
    )

    async def work(db):
        document = Document(
            organization_id=org_id,
            title="Handbook",
            source_type=DocumentSourceType.TXT,
            status=DocumentStatus.READY,
            chunk_count=3,
        )
        db.add(document)
        await db.flush()
        for index, (content, vector) in enumerate(
            [(GENERAL, _axis(0)), (SPEC, _axis(1)), (RECALL, _axis(2))]
        ):
            db.add(
                DocumentChunk(
                    organization_id=org_id,
                    document_id=document.id,
                    chunk_index=index,
                    content=content,
                    token_count=10,
                    embedding=vector,
                )
            )
        await db.commit()

    run_in_db(work)
    return org_id


def _retrieve(run_in_db, org_id, question=QUESTION, history=(), llm=None, **config):
    embedder = FakeEmbedder()

    async def work(db):
        return await retrieve(
            db,
            org_id,
            question,
            history,
            config=PipelineConfig(**config),
            embedder=embedder,
            reranker=RerankerService("fake", model=FakeCrossEncoder()),
            llm=llm,
        )

    return run_in_db(work), embedder


def _contents(result) -> list[str]:
    return [chunk.content for chunk in result.chunks]


# ---------- each stage can be switched off ----------


def test_dense_only(org, run_in_db):
    result, _ = _retrieve(run_in_db, org, use_keyword=False, use_rerank=False, top_k=1)

    assert _contents(result) == [GENERAL]
    assert set(result.timings_ms) == {"search"}


def test_hybrid_adds_keyword_matches(org, run_in_db):
    result, _ = _retrieve(run_in_db, org, use_rerank=False, top_k=1)

    assert _contents(result) == [RECALL]  # matched by both searches beats dense's favourite


def test_rerank_picks_the_best_candidate(org, run_in_db):
    result, _ = _retrieve(run_in_db, org, top_k=1)

    assert _contents(result) == [SPEC]
    assert 0 < result.chunks[0].score <= 1  # reranker relevance, not an RRF score
    assert set(result.timings_ms) == {"search", "rerank"}


def test_rerank_reads_more_candidates_than_it_keeps(org, run_in_db):
    # top_k=1 without rerank would only ever see the single best search result
    without, _ = _retrieve(run_in_db, org, use_keyword=False, use_rerank=False, top_k=1)
    with_rerank, _ = _retrieve(run_in_db, org, use_keyword=False, top_k=1)

    assert _contents(without) == [GENERAL]
    assert _contents(with_rerank) == [SPEC]


def test_rewrite_only_for_follow_ups(org, run_in_db):
    history = [
        HistoryMessage("user", "Is the XR-9000 affected by a recall?"),
        HistoryMessage("assistant", "Yes, units made in 2025 [1]."),
    ]
    llm = FakeLLM(["Do recalled XR-9000 units get a free replacement?"])

    first, first_embedder = _retrieve(run_in_db, org, question="what do I get?", llm=llm)
    follow_up, embedder = _retrieve(run_in_db, org, "what do I get?", history, llm=llm)

    assert first.search_query == "what do I get?"  # no history → no rewrite, no LLM call
    assert follow_up.question == "what do I get?"
    assert follow_up.search_query == "Do recalled XR-9000 units get a free replacement?"
    assert embedder.queries == [follow_up.search_query]  # the rewrite is what's searched
    assert "rewrite" in follow_up.timings_ms and "rewrite" not in first.timings_ms
    assert len(llm.requests) == 1


def test_rewrite_switched_off(org, run_in_db):
    history = [HistoryMessage("user", "Is the XR-9000 recalled?")]
    llm = FakeLLM([])  # would fail if called

    result, _ = _retrieve(run_in_db, org, "what do I get?", history, llm=llm, use_rewrite=False)

    assert result.search_query == "what do I get?"


def test_empty_knowledge_base(client, auth_headers, run_in_db):
    org_id = uuid.UUID(
        client.get("/api/v1/orgs", headers=auth_headers("bob@test.com")).json()[0]["id"]
    )

    result, _ = _retrieve(run_in_db, org_id)

    assert result.chunks == []


def test_config_comes_from_settings(monkeypatch):
    monkeypatch.setattr(settings, "rewrite_enabled", True)
    monkeypatch.setattr(settings, "keyword_search_enabled", False)
    monkeypatch.setattr(settings, "rerank_enabled", True)

    config = PipelineConfig.from_settings(top_k=3)

    assert (config.use_rewrite, config.use_keyword, config.use_rerank) == (True, False, True)
    assert config.top_k == 3


# ---------- context builder ----------


def _chunk(content: str) -> RetrievedChunk:
    return RetrievedChunk(uuid.uuid4(), uuid.uuid4(), "Doc", content, 0, None, None, 0.5)


def test_context_drops_repeated_text():
    chunks = [_chunk("Returns within 30 days."), _chunk("returns  within 30 days."), _chunk("B")]

    assert [c.content for c in build_context(chunks, 1000)] == ["Returns within 30 days.", "B"]


def test_context_stays_within_the_budget_but_keeps_the_best_chunk():
    chunks = [_chunk("a" * 80), _chunk("b" * 30), _chunk("c" * 10)]

    assert [c.content[0] for c in build_context(chunks, 100)] == ["a"]
    assert [c.content[0] for c in build_context(chunks, 50)] == ["a"]  # alone over budget


# ---------- the chat uses the pipeline ----------


def test_chat_answers_from_the_full_pipeline(client, auth_headers, org, monkeypatch):
    monkeypatch.setattr(settings, "rerank_enabled", True)
    headers = {**auth_headers("alice@test.com"), "X-Organization-Id": str(org)}
    llm = FakeLLM(["The XR-9000 has a 24 month warranty [1]."])
    monkeypatch.setattr("app.retrieval.pipeline.get_embedding_service", lambda: FakeEmbedder())
    monkeypatch.setattr(
        "app.retrieval.pipeline.get_reranker_service",
        lambda: RerankerService("fake", model=FakeCrossEncoder()),
    )
    monkeypatch.setattr("app.rag.answer.get_llm_service", lambda: llm)

    response = client.post(CHAT, headers=headers, json={"question": QUESTION})

    citation = response.json()["assistant_message"]["citations"][0]
    assert citation["snippet"] == SPEC  # the reranker's pick reached the answer
    sources = llm.requests[0][1]["content"]
    assert sources.index(SPEC) < sources.index(RECALL)  # best source is [1]
