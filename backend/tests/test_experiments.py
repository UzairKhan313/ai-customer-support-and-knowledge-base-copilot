"""M56: experiments: the same dataset searched with several setups, side by side."""

import json
import uuid

import pytest

from app.core.queue import QueueUnavailableError
from app.evaluation.ragas_runner import run_experiment
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.models.membership import MemberRole
from app.retrieval.reranker import RerankerService
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.llm import LLMResponse
from tests.conftest import TestSession

EVAL = "/api/v1/evaluation"


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


class FakeEmbedder:
    """Every question looks most like the Shipping chunk: meaning-only search gets it wrong."""

    async def aembed_query(self, query: str) -> list[float]:
        return _axis(1)

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        return [_axis(1) for _ in texts]


class PreferReturnsCrossEncoder:
    """A reranker that knows better: scores the returns text highest."""

    def rerank(self, query, documents, batch_size=32):
        return [5.0 if "returned" in document else -5.0 for document in documents]


class FakeLLM:
    providers = ["fake"]

    async def complete(self, messages, **options) -> LLMResponse:
        system = messages[0]["content"]
        if "strict evaluator" not in system:
            return LLMResponse("Within 30 days [1].", "fake", "model", 1, 1, 10)
        reply = {
            "factual claims": {"claims": [{"claim": "30 days", "supported": True}]},
            "3 different questions": {"questions": ["Return window?"], "noncommittal": False},
            "was useful": {"sources": [{"source": 1, "useful": True}]},
            "CORRECT ANSWER into its statements": {
                "statements": [{"statement": "30 days", "in_sources": True}]
            },
        }
        for marker, value in reply.items():
            if marker in system:
                return LLMResponse(json.dumps(value), "fake", "model", 1, 1, 1)
        raise AssertionError(system)


@pytest.fixture
def alice(client, auth_headers):
    headers = auth_headers("alice@test.com")
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


@pytest.fixture
def search_fakes(monkeypatch):
    monkeypatch.setattr("app.retrieval.pipeline.get_embedding_service", lambda: FakeEmbedder())
    reranker = RerankerService("fake", model=PreferReturnsCrossEncoder())
    monkeypatch.setattr("app.evaluation.retrieval_eval.get_reranker_service", lambda: reranker)
    monkeypatch.setattr("app.retrieval.pipeline.get_reranker_service", lambda: reranker)


@pytest.fixture
def queued(monkeypatch) -> list:
    jobs: list = []

    async def fake_enqueue(name, *args, **kwargs):
        jobs.append((name, *args))
        return "job-1"

    monkeypatch.setattr("app.api.v1.evaluation.enqueue", fake_enqueue)
    return jobs


@pytest.fixture
def dataset(client, alice, run_in_db, search_fakes) -> str:
    """Two documents; the question's answer is in Return Policy."""
    org_id = uuid.UUID(alice["X-Organization-Id"])

    async def work(db):
        ids = {}
        for title, text, axis in [
            ("Return Policy", "Unused items can be returned within 30 days.", 0),
            ("Shipping", "We ship worldwide in 5 days.", 1),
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
                    content=text,
                    token_count=8,
                    embedding=_axis(axis),
                )
            )
            ids[title] = str(document.id)
        await db.commit()
        return ids

    documents = run_in_db(work)
    dataset_id = client.post(f"{EVAL}/datasets", headers=alice, json={"name": "Basics"}).json()[
        "id"
    ]
    body = {
        "question": "How long do I have to return something?",
        "expected_answer": "30 days",
        "relevant_document_ids": [documents["Return Policy"]],
    }
    client.post(f"{EVAL}/datasets/{dataset_id}/questions", headers=alice, json=body)
    return dataset_id


def _start(client, headers, dataset_id: str, **body):
    return client.post(f"{EVAL}/datasets/{dataset_id}/experiments", headers=headers, json=body)


def test_search_scores_for_every_setup_at_once(client, alice, dataset, queued):
    response = _start(client, alice, dataset, top_k=1)

    assert response.status_code == 201
    experiment = response.json()
    assert [setup["key"] for setup in experiment["setups"]] == ["dense", "hybrid", "hybrid_rerank"]
    dense, hybrid, reranked = experiment["setups"]
    assert dense["label"] == "Meaning only"
    assert dense["settings"] == {"use_keyword": False, "use_rerank": False, "top_k": 1}
    # Meaning-only puts Shipping first (top 1 = a miss); the reranker fixes the order
    assert dense["retrieval"]["hit_rate"] == 0.0
    assert reranked["retrieval"]["hit_rate"] == 1.0
    assert reranked["retrieval"]["mrr"] == 1.0
    assert all(setup["run"] is None for setup in experiment["setups"])
    assert queued == []  # search scores only: nothing for the worker


def test_choose_which_setups(client, alice, dataset, queued):
    experiment = _start(client, alice, dataset, setups=["hybrid", "hybrid_rerank"]).json()

    assert [setup["key"] for setup in experiment["setups"]] == ["hybrid", "hybrid_rerank"]


@pytest.mark.parametrize(
    "body",
    [
        {"setups": ["dense"]},  # nothing to compare with
        {"setups": ["dense", "dense"]},
        {"setups": ["dense", "magic"]},
        {"top_k": 0},
    ],
)
def test_bad_experiments_are_rejected(client, alice, dataset, queued, body):
    assert _start(client, alice, dataset, **body).status_code == 422


def test_needs_relevant_documents_unless_grading(client, alice, queued, search_fakes):
    dataset_id = client.post(f"{EVAL}/datasets", headers=alice, json={"name": "No docs"}).json()[
        "id"
    ]
    body = {"question": "Q?", "expected_answer": "A"}
    client.post(f"{EVAL}/datasets/{dataset_id}/questions", headers=alice, json=body)

    assert _start(client, alice, dataset_id).status_code == 422
    graded = _start(client, alice, dataset_id, grade_answers=True)
    assert graded.status_code == 201
    assert graded.json()["setups"][0]["retrieval"] is None  # nothing to compare search with


def test_grading_answers_queues_one_run_per_setup(client, alice, dataset, queued):
    experiment = _start(client, alice, dataset, grade_answers=True).json()

    runs = [setup["run"] for setup in experiment["setups"]]
    assert all(run["status"] == "queued" for run in runs)
    assert [run["settings"]["use_rerank"] for run in runs] == [False, False, True]
    assert queued == [("run_experiment_task", experiment["id"])]
    # The dataset's own run list stays for single runs
    assert client.get(f"{EVAL}/datasets/{dataset}/runs", headers=alice).json() == []


def test_the_worker_grades_the_setups_one_after_another(client, alice, dataset, queued, run_in_db):
    experiment = _start(client, alice, dataset, grade_answers=True).json()

    async def work(db):
        return await run_experiment(
            TestSession,  # the test database (the worker uses AsyncSessionLocal)
            uuid.UUID(experiment["id"]),
            llm=FakeLLM(),
            embedder=FakeEmbedder(),
            pause_seconds=0,
        )

    statuses = run_in_db(work)

    assert [status.value for status in statuses] == ["completed"] * 3
    detail = client.get(f"{EVAL}/experiments/{experiment['id']}", headers=alice).json()
    assert detail["dataset_name"] == "Basics"
    assert all(setup["run"]["summary"]["faithfulness"] == 1.0 for setup in detail["setups"])


def test_one_graded_experiment_at_a_time(client, alice, dataset, queued):
    _start(client, alice, dataset, grade_answers=True)

    assert _start(client, alice, dataset, grade_answers=True).status_code == 409
    assert _start(client, alice, dataset).status_code == 201  # search-only is always fine


def test_no_queue_no_experiment(client, alice, dataset, monkeypatch):
    async def down(*args, **kwargs):
        raise QueueUnavailableError("The job queue is unavailable")

    monkeypatch.setattr("app.api.v1.evaluation.enqueue", down)

    assert _start(client, alice, dataset, grade_answers=True).status_code == 503
    assert client.get(f"{EVAL}/datasets/{dataset}/experiments", headers=alice).json() == []


def test_list_and_delete(client, alice, dataset, queued):
    first = _start(client, alice, dataset).json()["id"]
    second = _start(client, alice, dataset, setups=["dense", "hybrid"]).json()["id"]

    listed = client.get(f"{EVAL}/datasets/{dataset}/experiments", headers=alice).json()
    assert [experiment["id"] for experiment in listed] == [second, first]

    assert client.delete(f"{EVAL}/experiments/{first}", headers=alice).status_code == 204
    assert client.get(f"{EVAL}/experiments/{first}", headers=alice).status_code == 404


def test_an_experiment_with_runs_going_cant_be_deleted(client, alice, dataset, queued):
    experiment = _start(client, alice, dataset, grade_answers=True).json()

    assert client.delete(f"{EVAL}/experiments/{experiment['id']}", headers=alice).status_code == 409


def test_members_read_admins_start(client, alice, dataset, queued, auth_headers, add_member):
    member = auth_headers("carol@test.com")
    add_member("carol@test.com", alice["X-Organization-Id"], MemberRole.MEMBER)
    member["X-Organization-Id"] = alice["X-Organization-Id"]
    experiment = _start(client, alice, dataset).json()

    assert _start(client, member, dataset).status_code == 403
    assert client.get(f"{EVAL}/experiments/{experiment['id']}", headers=member).status_code == 200


def test_other_workspaces_cant_see_experiments(client, alice, dataset, queued, auth_headers):
    experiment = _start(client, alice, dataset).json()
    bob = auth_headers("bob@test.com")
    bob["X-Organization-Id"] = client.get("/api/v1/orgs", headers=bob).json()[0]["id"]

    assert client.get(f"{EVAL}/experiments/{experiment['id']}", headers=bob).status_code == 404
