"""M55: evaluation runs: queued by the API, answered and graded by the worker."""

import json
import uuid

import pytest

from app.core.queue import QueueUnavailableError
from app.evaluation.ragas_runner import run_evaluation
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.models.membership import MemberRole
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.llm import LLMError, LLMResponse

EVAL = "/api/v1/evaluation"
SEARCH = {"use_keyword": False, "use_rerank": False, "top_k": 3}


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


class FakeEmbedder:
    async def aembed_query(self, query: str) -> list[float]:
        return _axis(0)

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        return [_axis(0) for _ in texts]  # every generated question matches: relevancy 1


class FakeLLM:
    """The assistant answers; as a judge, it replies by the kind of prompt it gets."""

    providers = ["fake"]

    def __init__(self, *, fail_judging: str | None = None, fail_answers: bool = False) -> None:
        self.fail_judging = fail_judging
        self.fail_answers = fail_answers
        self.calls = 0

    async def complete(self, messages, **options) -> LLMResponse:
        self.calls += 1
        system = messages[0]["content"]
        if "strict evaluator" not in system:
            if self.fail_answers:
                raise LLMError("All LLM providers failed: rate limited")
            return LLMResponse("Within 30 days [1].", "fake", "model", 10, 5, 42)
        replies = {
            "factual claims": {"claims": [{"claim": "30 days", "supported": True}]},
            "3 different questions": {"questions": ["Return window?"], "noncommittal": False},
            "was useful": {"sources": [{"source": 1, "useful": True}]},
            "CORRECT ANSWER into its statements": {
                "statements": [
                    {"statement": "30 days", "in_sources": True},
                    {"statement": "unused", "in_sources": False},
                ]
            },
        }
        for marker, reply in replies.items():
            if marker in system:
                if marker == self.fail_judging:
                    return LLMResponse("Sorry, no JSON today", "fake", "model", 1, 1, 1)
                return LLMResponse(json.dumps(reply), "fake", "model", 10, 10, 5)
        raise AssertionError(f"Unexpected prompt: {system}")


@pytest.fixture
def alice(client, auth_headers):
    headers = auth_headers("alice@test.com")
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


@pytest.fixture
def queued(monkeypatch) -> list:
    """Jobs the API asked the worker to run (instead of a real Redis queue)."""
    jobs: list = []

    async def fake_enqueue(name, *args, **kwargs):
        jobs.append((name, *args))
        return "job-1"

    monkeypatch.setattr("app.api.v1.evaluation.enqueue", fake_enqueue)
    return jobs


@pytest.fixture
def dataset(client, alice, run_in_db) -> dict:
    org_id = uuid.UUID(alice["X-Organization-Id"])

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
                content="Unused items can be returned within 30 days.",
                token_count=9,
                embedding=_axis(0),
            )
        )
        await db.commit()
        return str(document.id)

    document_id = run_in_db(work)
    dataset_id = client.post(f"{EVAL}/datasets", headers=alice, json={"name": "Basics"}).json()[
        "id"
    ]
    for question, relevant in [("Return window?", [document_id]), ("Refunds?", [])]:
        body = {
            "question": question,
            "expected_answer": "30 days, unused items",
            "relevant_document_ids": relevant,
        }
        client.post(f"{EVAL}/datasets/{dataset_id}/questions", headers=alice, json=body)
    return {"id": dataset_id, "document_id": document_id}


def _start(client, headers, dataset_id: str, **body):
    return client.post(f"{EVAL}/datasets/{dataset_id}/runs", headers=headers, json=body or SEARCH)


def _work(run_in_db, run_id: str, llm: FakeLLM):
    """What the worker does with the queued job."""

    async def work(db):
        return await run_evaluation(
            db, uuid.UUID(run_id), llm=llm, embedder=FakeEmbedder(), pause_seconds=0
        )

    return run_in_db(work)


def _detail(client, headers, run_id: str) -> dict:
    return client.get(f"{EVAL}/runs/{run_id}", headers=headers).json()


# ---------- starting a run ----------


def test_starting_a_run_queues_it(client, alice, dataset, queued):
    response = _start(client, alice, dataset["id"])

    assert response.status_code == 202
    run = response.json()
    assert run["status"] == "queued"
    assert run["question_count"] == 2 and run["completed_count"] == 0
    assert run["settings"] == SEARCH
    assert queued == [("run_evaluation_task", run["id"])]


def test_one_run_at_a_time(client, alice, dataset, queued):
    _start(client, alice, dataset["id"])

    assert _start(client, alice, dataset["id"]).status_code == 409


def test_an_empty_dataset_cant_be_run(client, alice, queued):
    empty = client.post(f"{EVAL}/datasets", headers=alice, json={"name": "Empty"}).json()["id"]

    assert _start(client, alice, empty).status_code == 422


def test_big_datasets_are_refused(client, alice, dataset, queued, monkeypatch):
    monkeypatch.setattr("app.api.v1.evaluation.settings.eval_max_questions", 1)

    response = _start(client, alice, dataset["id"])

    assert response.status_code == 422 and "at most 1" in response.json()["detail"]


def test_no_queue_no_run(client, alice, dataset, monkeypatch):
    async def down(*args, **kwargs):
        raise QueueUnavailableError("The job queue is unavailable")

    monkeypatch.setattr("app.api.v1.evaluation.enqueue", down)

    assert _start(client, alice, dataset["id"]).status_code == 503
    runs = client.get(f"{EVAL}/datasets/{dataset['id']}/runs", headers=alice).json()
    assert runs == []  # not left behind looking "queued" forever


def test_members_can_read_but_not_start(client, alice, dataset, queued, auth_headers, add_member):
    member = auth_headers("carol@test.com")
    add_member("carol@test.com", alice["X-Organization-Id"], MemberRole.MEMBER)
    member["X-Organization-Id"] = alice["X-Organization-Id"]

    assert _start(client, member, dataset["id"]).status_code == 403
    assert client.get(f"{EVAL}/datasets/{dataset['id']}/runs", headers=member).status_code == 200


# ---------- the worker ----------


def test_the_worker_answers_and_grades_every_question(client, alice, dataset, queued, run_in_db):
    run_id = _start(client, alice, dataset["id"]).json()["id"]
    llm = FakeLLM()

    assert _work(run_in_db, run_id, llm) == "completed"

    detail = _detail(client, alice, run_id)
    run, results = detail["run"], detail["results"]
    assert detail["dataset_name"] == "Basics"
    assert run["status"] == "completed" and run["completed_count"] == 2
    assert llm.calls == 2 * 5  # per question: 1 answer + 4 judge calls

    first = results[0]
    assert first["question"] == "Return window?"
    assert first["answer"] == "Within 30 days [1]."
    assert first["sources"][0]["title"] == "Return Policy"
    assert first["faithfulness"] == 1.0
    assert first["answer_relevancy"] == 1.0
    assert first["context_precision"] == 1.0
    assert first["context_recall"] == 0.5  # "unused" isn't in the sources
    assert first["retrieval"] == {
        "hit": 1.0,
        "precision": 1.0,
        "recall": 1.0,
        "reciprocal_rank": 1.0,
    }
    assert first["judgements"]["context_recall"][1]["statement"] == "unused"
    assert results[1]["retrieval"] is None  # no relevant documents ticked

    summary = run["summary"]
    assert summary["faithfulness"] == 1.0 and summary["context_recall"] == 0.5
    assert summary["hit_rate"] == 1.0  # over the 1 question with relevant documents
    assert summary["failed_questions"] == 0


def test_a_failed_judge_call_costs_only_that_score(client, alice, dataset, queued, run_in_db):
    run_id = _start(client, alice, dataset["id"]).json()["id"]

    _work(run_in_db, run_id, FakeLLM(fail_judging="factual claims"))

    detail = _detail(client, alice, run_id)
    first = detail["results"][0]
    assert first["faithfulness"] is None
    assert first["context_recall"] == 0.5  # the other scores are still there
    assert "faithfulness" in first["error"]
    assert detail["run"]["status"] == "completed"
    assert detail["run"]["summary"]["faithfulness"] is None  # never measured


def test_a_run_fails_when_nothing_can_be_answered(client, alice, dataset, queued, run_in_db):
    run_id = _start(client, alice, dataset["id"]).json()["id"]

    assert _work(run_in_db, run_id, FakeLLM(fail_answers=True)) == "failed"

    run = _detail(client, alice, run_id)["run"]
    assert run["status"] == "failed"
    assert "rate limited" in run["error"]
    assert run["finished_at"] is not None


def test_a_deleted_run_is_skipped_by_the_worker(client, alice, run_in_db):
    assert _work(run_in_db, str(uuid.uuid4()), FakeLLM()) is None


# ---------- reading and deleting ----------


def test_runs_are_listed_newest_first(client, alice, dataset, queued, run_in_db):
    first = _start(client, alice, dataset["id"]).json()["id"]
    _work(run_in_db, first, FakeLLM())
    second = _start(client, alice, dataset["id"], use_keyword=False, use_rerank=False, top_k=1)

    runs = client.get(f"{EVAL}/datasets/{dataset['id']}/runs", headers=alice).json()

    assert [run["id"] for run in runs] == [second.json()["id"], first]


def test_delete_a_finished_run_only(client, alice, dataset, queued, run_in_db):
    run_id = _start(client, alice, dataset["id"]).json()["id"]
    assert client.delete(f"{EVAL}/runs/{run_id}", headers=alice).status_code == 409  # queued

    _work(run_in_db, run_id, FakeLLM())

    assert client.delete(f"{EVAL}/runs/{run_id}", headers=alice).status_code == 204
    assert client.get(f"{EVAL}/runs/{run_id}", headers=alice).status_code == 404


def test_other_workspaces_cant_see_runs(client, alice, dataset, queued, auth_headers):
    run_id = _start(client, alice, dataset["id"]).json()["id"]
    bob = auth_headers("bob@test.com")
    bob["X-Organization-Id"] = client.get("/api/v1/orgs", headers=bob).json()[0]["id"]

    assert client.get(f"{EVAL}/runs/{run_id}", headers=bob).status_code == 404
