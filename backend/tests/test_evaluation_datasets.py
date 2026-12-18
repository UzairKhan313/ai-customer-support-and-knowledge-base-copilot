import uuid

import pytest

from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.models.membership import MemberRole

EVAL = "/api/v1/evaluation"


def _headers(client, auth_headers, email: str) -> dict[str, str]:
    headers = auth_headers(email)
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


@pytest.fixture
def alice(client, auth_headers):
    return _headers(client, auth_headers, "alice@test.com")


def _add_documents(run_in_db, org_id: str, *titles: str) -> list[str]:
    async def work(db):
        documents = [
            Document(
                organization_id=uuid.UUID(org_id),
                title=title,
                source_type=DocumentSourceType.TXT,
                status=DocumentStatus.READY,
            )
            for title in titles
        ]
        db.add_all(documents)
        await db.commit()
        return [str(document.id) for document in documents]

    return run_in_db(work)


@pytest.fixture
def documents(alice, run_in_db) -> list[str]:
    return _add_documents(run_in_db, alice["X-Organization-Id"], "Return Policy", "Shipping")


@pytest.fixture
def dataset(client, alice) -> dict:
    response = client.post(
        f"{EVAL}/datasets", headers=alice, json={"name": "  Support basics ", "description": ""}
    )
    assert response.status_code == 201
    return response.json()


def _questions_url(dataset: dict) -> str:
    return f"{EVAL}/datasets/{dataset['id']}/questions"


def _import(client, headers, dataset: dict, text: str):
    files = {"file": ("questions.csv", text.encode("utf-8-sig"), "text/csv")}
    return client.post(f"{EVAL}/datasets/{dataset['id']}/import", headers=headers, files=files)


# ---------- datasets ----------


def test_create_and_list_datasets(client, alice, dataset):
    assert dataset["name"] == "Support basics"  # trimmed
    assert dataset["description"] is None and dataset["question_count"] == 0

    listed = client.get(f"{EVAL}/datasets", headers=alice).json()

    assert [d["name"] for d in listed] == ["Support basics"]


def test_dataset_names_are_unique_per_workspace(client, alice, dataset, auth_headers):
    duplicate = client.post(f"{EVAL}/datasets", headers=alice, json={"name": "support BASICS"})
    assert duplicate.status_code == 409

    bob = _headers(client, auth_headers, "bob@test.com")  # another workspace: fine
    assert (
        client.post(f"{EVAL}/datasets", headers=bob, json={"name": "Support basics"}).status_code
        == 201
    )


def test_rename_and_describe_a_dataset(client, alice, dataset):
    url = f"{EVAL}/datasets/{dataset['id']}"

    response = client.patch(url, headers=alice, json={"name": "Returns", "description": "Phase 7"})

    assert response.json()["name"] == "Returns"
    assert response.json()["description"] == "Phase 7"
    assert client.patch(url, headers=alice, json={"name": ""}).status_code == 422


def test_deleting_a_dataset_deletes_its_questions(client, alice, dataset):
    body = {"question": "Return window?", "expected_answer": "30 days"}
    client.post(_questions_url(dataset), headers=alice, json=body)

    assert client.delete(f"{EVAL}/datasets/{dataset['id']}", headers=alice).status_code == 204
    assert client.get(_questions_url(dataset), headers=alice).status_code == 404


# ---------- questions ----------


def test_add_edit_and_delete_a_question(client, alice, dataset, documents):
    body = {
        "question": "How long do I have to return a laptop?",
        "expected_answer": "30 days from delivery.",
        "relevant_document_ids": [documents[0], documents[0]],
    }
    created = client.post(_questions_url(dataset), headers=alice, json=body)
    assert created.status_code == 201
    question = created.json()
    assert question["relevant_document_ids"] == [documents[0]]  # repeat dropped

    url = f"{_questions_url(dataset)}/{question['id']}"
    edited = client.patch(url, headers=alice, json={"expected_answer": "30 days."}).json()
    assert edited["expected_answer"] == "30 days."
    assert edited["question"] == body["question"]  # unchanged
    assert (
        client.get(f"{EVAL}/datasets/{dataset['id']}", headers=alice).json()["question_count"] == 1
    )

    assert client.delete(url, headers=alice).status_code == 204
    assert client.get(_questions_url(dataset), headers=alice).json() == []


@pytest.mark.parametrize(
    "body",
    [
        {"question": "  ", "expected_answer": "30 days"},
        {"question": "Return window?"},
        {"question": "x" * 2001, "expected_answer": "30 days"},
    ],
)
def test_invalid_questions_are_rejected(client, alice, dataset, body):
    assert client.post(_questions_url(dataset), headers=alice, json=body).status_code == 422


def test_relevant_documents_must_be_this_workspaces(
    client, alice, dataset, auth_headers, run_in_db
):
    bob = _headers(client, auth_headers, "bob@test.com")
    [bobs_document] = _add_documents(run_in_db, bob["X-Organization-Id"], "Bob's secrets")
    body = {"question": "Q?", "expected_answer": "A", "relevant_document_ids": [bobs_document]}

    assert client.post(_questions_url(dataset), headers=alice, json=body).status_code == 422


def test_members_read_but_only_admins_write(client, alice, dataset, auth_headers, add_member):
    member = auth_headers("carol@test.com")
    add_member("carol@test.com", alice["X-Organization-Id"], MemberRole.MEMBER)
    member["X-Organization-Id"] = alice["X-Organization-Id"]

    assert client.get(f"{EVAL}/datasets", headers=member).status_code == 200
    assert client.get(_questions_url(dataset), headers=member).status_code == 200
    body = {"question": "Q?", "expected_answer": "A"}
    assert client.post(_questions_url(dataset), headers=member, json=body).status_code == 403
    assert client.post(f"{EVAL}/datasets", headers=member, json={"name": "X"}).status_code == 403


def test_other_workspaces_datasets_are_invisible(client, dataset, auth_headers):
    bob = _headers(client, auth_headers, "bob@test.com")

    assert client.get(f"{EVAL}/datasets/{dataset['id']}", headers=bob).status_code == 404
    assert client.get(_questions_url(dataset), headers=bob).status_code == 404


# ---------- CSV import ----------


def test_import_csv(client, alice, dataset, documents):
    text = (
        "question,expected_answer,relevant_documents\n"
        "Return window for laptops?,30 days,Return Policy\n"
        "\n"
        '"Shipping to Canada, and cost?",Yes; $15,shipping ; return policy\n'
        "Gift cards?,Not refundable,\n"
    )

    response = _import(client, alice, dataset, text)

    assert response.status_code == 200 and response.json() == {"imported": 3}
    questions = client.get(_questions_url(dataset), headers=alice).json()
    assert [q["question"] for q in questions] == [
        "Return window for laptops?",
        "Shipping to Canada, and cost?",
        "Gift cards?",
    ]
    assert questions[1]["relevant_document_ids"] == [documents[1], documents[0]]  # by title
    assert questions[2]["relevant_document_ids"] == []


def test_import_is_all_or_nothing(client, alice, dataset, documents):
    text = (
        "question,expected_answer,relevant_documents\n"
        "Fine question,Fine answer,Return Policy\n"
        ",Missing question,\n"
        "Unknown document?,Yes,Warranty\n"
    )

    response = _import(client, alice, dataset, text)

    assert response.status_code == 422
    problems = response.json()["detail"]["problems"]
    assert problems == [
        {"row": 3, "message": "The question is empty or too long."},
        {"row": 4, "message": 'No document is called "Warranty".'},
    ]
    assert client.get(_questions_url(dataset), headers=alice).json() == []  # nothing added


@pytest.mark.parametrize(
    "text",
    ["question;answer\nQ;A\n", "question,expected_answer\n", ""],
)
def test_import_needs_the_right_columns_and_rows(client, alice, dataset, text):
    assert _import(client, alice, dataset, text).status_code == 422


def test_import_reports_ambiguous_titles(client, alice, dataset, run_in_db):
    _add_documents(run_in_db, alice["X-Organization-Id"], "FAQ", "faq")
    text = "question,expected_answer,relevant_documents\nQ?,A,FAQ\n"

    problems = _import(client, alice, dataset, text).json()["detail"]["problems"]

    assert problems == [{"row": 2, "message": '2 documents are called "FAQ".'}]
