"""M54: running a dataset's questions through search and scoring what was found."""

import uuid

import pytest

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.retrieval.reranker import RerankerService
from app.services.embeddings import EMBEDDING_DIMENSIONS

EVAL = "/api/v1/evaluation"
DENSE_ONLY = {"use_keyword": False, "use_rerank": False}


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


# Each topic has its own direction: a question is "about" one topic
TOPICS = {"return": 0, "ship": 1, "warranty": 2}


class FakeEmbedder:
    async def aembed_query(self, query: str) -> list[float]:
        for word, position in TOPICS.items():
            if word in query.lower():
                return _axis(position)
        return _axis(9)  # about nothing we have


class ReversingCrossEncoder:
    """A reranker that scores later candidates higher: proves the reranked order is used."""

    def rerank(self, query, documents, batch_size=32):
        return [float(index) for index, _ in enumerate(documents)]


@pytest.fixture
def alice(client, auth_headers):
    headers = auth_headers("alice@test.com")
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


@pytest.fixture
def documents(alice, run_in_db, monkeypatch) -> dict[str, str]:
    """Return Policy (2 chunks about returns), Shipping, Warranty: one topic each."""
    monkeypatch.setattr("app.retrieval.pipeline.get_embedding_service", lambda: FakeEmbedder())
    org_id = uuid.UUID(alice["X-Organization-Id"])

    async def work(db):
        ids = {}
        for title, topic, chunks in [
            ("Return Policy", "return", 2),
            ("Shipping", "ship", 1),
            ("Warranty", "warranty", 1),
        ]:
            document = Document(
                organization_id=org_id,
                title=title,
                source_type=DocumentSourceType.TXT,
                status=DocumentStatus.READY,
                chunk_count=chunks,
            )
            db.add(document)
            await db.flush()
            for index in range(chunks):
                vector = _axis(TOPICS[topic])
                vector[5] = 0.1 * index  # the 2nd chunk is a slightly worse match
                db.add(
                    DocumentChunk(
                        organization_id=org_id,
                        document_id=document.id,
                        chunk_index=index,
                        content=f"{title} part {index}",
                        token_count=5,
                        embedding=vector,
                    )
                )
            ids[title] = str(document.id)
        await db.commit()
        return ids

    return run_in_db(work)


@pytest.fixture
def dataset(client, alice, documents) -> str:
    dataset_id = client.post(f"{EVAL}/datasets", headers=alice, json={"name": "Basics"}).json()[
        "id"
    ]
    for question, answer, relevant in [
        ("How do I return a laptop?", "Within 30 days", ["Return Policy"]),
        ("Do you ship to Canada?", "Yes", ["Shipping"]),
        ("Is there a warranty on returns?", "Two years", ["Warranty", "Return Policy"]),
        ("Gift cards?", "No", []),  # no relevant documents: skipped
    ]:
        body = {
            "question": question,
            "expected_answer": answer,
            "relevant_document_ids": [documents[title] for title in relevant],
        }
        assert (
            client.post(
                f"{EVAL}/datasets/{dataset_id}/questions", headers=alice, json=body
            ).status_code
            == 201
        )
    return dataset_id


def _check(client, headers, dataset_id: str, **body):
    return client.post(f"{EVAL}/datasets/{dataset_id}/retrieval-check", headers=headers, json=body)


def test_scores_every_question(client, alice, dataset, documents):
    response = _check(client, alice, dataset, top_k=1, **DENSE_ONLY)

    assert response.status_code == 200
    data = response.json()
    assert data["settings"] == {"use_keyword": False, "use_rerank": False, "top_k": 1}
    assert data["skipped"] == 1  # "Gift cards?" has no relevant documents
    returns, shipping, warranty = data["results"]

    assert returns["hit"] and returns["first_relevant_rank"] == 1
    assert returns["found"] == [
        {"document_id": documents["Return Policy"], "title": "Return Policy", "relevant": True}
    ]
    assert shipping["precision"] == 1.0 and shipping["recall"] == 1.0
    # "warranty ... returns" matches the Warranty topic first; with top_k=1 only that counts
    assert warranty["recall"] == 0.5  # 1 of its 2 relevant documents found

    summary = data["summary"]
    assert summary["questions"] == 3
    assert summary["hit_rate"] == 1.0
    assert summary["recall"] == pytest.approx((1 + 1 + 0.5) / 3, abs=1e-4)


def test_a_document_counts_once_however_many_chunks(client, alice, dataset, documents):
    data = _check(client, alice, dataset, top_k=3, **DENSE_ONLY).json()

    found = [document["title"] for document in data["results"][0]["found"]]
    assert found.count("Return Policy") == 1  # its 2 chunks = 1 document


def test_a_missed_question(client, alice, dataset, documents, run_in_db):
    body = {
        "question": "Warranty length?",
        "expected_answer": "2 years",
        "relevant_document_ids": [documents["Shipping"]],
    }  # deliberately wrong document
    client.post(f"{EVAL}/datasets/{dataset}/questions", headers=alice, json=body)

    result = _check(client, alice, dataset, top_k=1, **DENSE_ONLY).json()["results"][-1]

    assert result["hit"] is False
    assert result["reciprocal_rank"] == 0.0 and result["first_relevant_rank"] is None
    assert result["found"][0] == {
        "document_id": documents["Warranty"],
        "title": "Warranty",
        "relevant": False,
    }


def test_the_reranker_order_is_the_one_scored(client, alice, dataset, monkeypatch):
    monkeypatch.setattr(
        "app.evaluation.retrieval_eval.get_reranker_service",
        lambda: RerankerService("fake", model=ReversingCrossEncoder()),
    )

    data = _check(client, alice, dataset, use_keyword=False, use_rerank=True, top_k=1).json()

    assert data["settings"]["use_rerank"] is True
    # The reversing reranker puts the WORST candidate first: returns is no longer found
    assert data["results"][0]["hit"] is False


def test_needs_questions_with_relevant_documents(client, alice, documents):
    dataset_id = client.post(f"{EVAL}/datasets", headers=alice, json={"name": "Empty"}).json()["id"]
    body = {"question": "Q?", "expected_answer": "A"}
    client.post(f"{EVAL}/datasets/{dataset_id}/questions", headers=alice, json=body)

    assert _check(client, alice, dataset_id, **DENSE_ONLY).status_code == 422


def test_top_k_is_limited(client, alice, dataset):
    assert _check(client, alice, dataset, top_k=0).status_code == 422
    assert _check(client, alice, dataset, top_k=21).status_code == 422


def test_other_workspaces_cannot_run_it(client, dataset, auth_headers):
    bob = auth_headers("bob@test.com")
    bob["X-Organization-Id"] = client.get("/api/v1/orgs", headers=bob).json()[0]["id"]

    assert _check(client, bob, dataset, **DENSE_ONLY).status_code == 404
