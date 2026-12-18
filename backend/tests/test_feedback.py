import uuid

import pytest

from app.models.conversation import Conversation, ConversationChannel, Message, MessageRole
from app.models.feedback import Feedback
from app.models.membership import MemberRole

CONVERSATIONS = "/api/v1/conversations"
PUBLIC = "/api/v1/public"
SHOP = "https://techstore.com"
VISITOR = "visitor_123"


def _headers(client, auth_headers, email: str) -> dict[str, str]:
    headers = auth_headers(email)
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


@pytest.fixture
def alice(client, auth_headers):
    return _headers(client, auth_headers, "alice@test.com")


def _add_chat(run_in_db, org_id: str, **conversation_fields) -> dict[str, str]:
    """A saved question + answer; returns their ids."""

    async def work(db):
        conversation = Conversation(
            organization_id=uuid.UUID(org_id), title="Returns", **conversation_fields
        )
        db.add(conversation)
        await db.flush()
        question = Message(
            conversation_id=conversation.id,
            organization_id=conversation.organization_id,
            role=MessageRole.USER,
            content="How long do I have to return something?",
        )
        db.add(question)
        await db.commit()  # separate transactions: the answer gets a later created_at
        answer = Message(
            conversation_id=conversation.id,
            organization_id=conversation.organization_id,
            role=MessageRole.ASSISTANT,
            content="Within 30 days [1].",
        )
        db.add(answer)
        await db.commit()
        return {
            "conversation": str(conversation.id),
            "question": str(question.id),
            "answer": str(answer.id),
        }

    return run_in_db(work)


@pytest.fixture
def chat(client, alice, run_in_db) -> dict[str, str]:
    user_id = client.get("/api/v1/auth/me", headers=alice).json()["id"]
    return _add_chat(run_in_db, alice["X-Organization-Id"], user_id=uuid.UUID(user_id))


def _url(chat: dict[str, str], message: str = "answer") -> str:
    return f"{CONVERSATIONS}/{chat['conversation']}/messages/{chat[message]}/feedback"


def _messages(client, headers, chat) -> list[dict]:
    return client.get(f"{CONVERSATIONS}/{chat['conversation']}/messages", headers=headers).json()


def _count_feedback(run_in_db) -> int:
    async def work(db):
        from sqlalchemy import func, select

        return await db.scalar(select(func.count()).select_from(Feedback))

    return run_in_db(work)


# ---------- dashboard chat ----------


def test_rating_is_saved_and_shown_on_the_message(client, alice, chat):
    response = client.put(_url(chat), headers=alice, json={"rating": "up"})

    assert response.status_code == 200
    assert response.json()["rating"] == "up"
    question, answer = _messages(client, alice, chat)
    assert question["feedback"] is None
    assert answer["feedback"]["rating"] == "up"


def test_rating_again_replaces_the_rating(client, alice, chat, run_in_db):
    client.put(_url(chat), headers=alice, json={"rating": "up"})

    body = {"rating": "down", "comment": "  It's 14 days for phones.  "}
    response = client.put(_url(chat), headers=alice, json=body)

    assert response.json()["comment"] == "It's 14 days for phones."
    assert _messages(client, alice, chat)[1]["feedback"]["rating"] == "down"
    assert _count_feedback(run_in_db) == 1  # one rating per answer


def test_thumbs_up_drops_the_comment(client, alice, chat):
    client.put(_url(chat), headers=alice, json={"rating": "down", "comment": "Wrong"})

    response = client.put(_url(chat), headers=alice, json={"rating": "up", "comment": "Wrong"})

    assert response.json()["comment"] is None


def test_blank_comment_is_saved_as_none(client, alice, chat):
    response = client.put(_url(chat), headers=alice, json={"rating": "down", "comment": "   "})

    assert response.json()["comment"] is None


@pytest.mark.parametrize("body", [{"rating": "meh"}, {}, {"rating": "down", "comment": "x" * 1001}])
def test_invalid_feedback_is_rejected(client, alice, chat, body):
    assert client.put(_url(chat), headers=alice, json=body).status_code == 422


def test_rating_can_be_taken_back(client, alice, chat):
    client.put(_url(chat), headers=alice, json={"rating": "up"})

    assert client.delete(_url(chat), headers=alice).status_code == 204
    assert _messages(client, alice, chat)[1]["feedback"] is None
    assert client.delete(_url(chat), headers=alice).status_code == 204  # nothing to remove


def test_only_answers_can_be_rated(client, alice, chat):
    response = client.put(_url(chat, "question"), headers=alice, json={"rating": "up"})

    assert response.status_code == 404


def test_other_peoples_answers_cannot_be_rated(client, alice, chat, auth_headers, add_member):
    # A teammate in the same workspace: dashboard conversations are personal
    bob = auth_headers("bob@test.com")
    add_member("bob@test.com", alice["X-Organization-Id"], MemberRole.MEMBER)
    bob["X-Organization-Id"] = alice["X-Organization-Id"]
    # Someone in another workspace
    carol = _headers(client, auth_headers, "carol@test.com")

    assert client.put(_url(chat), headers=bob, json={"rating": "down"}).status_code == 404
    assert client.put(_url(chat), headers=carol, json={"rating": "down"}).status_code == 404


def test_deleting_the_conversation_deletes_its_ratings(client, alice, chat, run_in_db):
    client.put(_url(chat), headers=alice, json={"rating": "up"})

    async def work(db):
        conversation = await db.get(Conversation, uuid.UUID(chat["conversation"]))
        await db.delete(conversation)
        await db.commit()

    run_in_db(work)
    assert _count_feedback(run_in_db) == 0


# ---------- website widget ----------


@pytest.fixture
def widget(client, alice, run_in_db) -> dict:
    assistant = client.get("/api/v1/assistants", headers=alice).json()[0]
    url = f"/api/v1/assistants/{assistant['id']}/api-key/allowed-domains"
    key = client.put(url, headers=alice, json={"allowed_domains": ["techstore.com"]}).json()
    ids = _add_chat(
        run_in_db,
        alice["X-Organization-Id"],
        channel=ConversationChannel.WIDGET,
        assistant_id=uuid.UUID(assistant["id"]),
        visitor_id=VISITOR,
    )
    return {"headers": {"X-Widget-Key": key["public_key"], "Origin": SHOP}, **ids}


def _widget_url(widget: dict, message: str = "answer") -> str:
    return f"{PUBLIC}/conversations/{widget['conversation']}/messages/{widget[message]}/feedback"


def test_visitor_rates_an_answer(client, widget):
    body = {"rating": "down", "comment": "Didn't help", "visitor_id": VISITOR}

    response = client.put(_widget_url(widget), headers=widget["headers"], json=body)

    assert response.status_code == 200
    history = client.get(
        f"{PUBLIC}/conversations/{widget['conversation']}/messages?visitor_id={VISITOR}",
        headers=widget["headers"],
    ).json()
    assert history[1]["feedback"]["rating"] == "down"  # shown again after a reload


def test_visitor_takes_the_rating_back(client, widget):
    body = {"rating": "up", "visitor_id": VISITOR}
    client.put(_widget_url(widget), headers=widget["headers"], json=body)

    response = client.delete(
        f"{_widget_url(widget)}?visitor_id={VISITOR}", headers=widget["headers"]
    )

    assert response.status_code == 204


def test_another_visitor_cannot_rate(client, widget):
    body = {"rating": "down", "visitor_id": "someone_else"}

    response = client.put(_widget_url(widget), headers=widget["headers"], json=body)

    assert response.status_code == 404


def test_widget_rating_needs_an_allowed_website(client, widget):
    headers = {**widget["headers"], "Origin": "https://evil.com"}
    body = {"rating": "down", "visitor_id": VISITOR}

    assert client.put(_widget_url(widget), headers=headers, json=body).status_code == 403


def test_dashboard_and_widget_ratings_stay_apart(client, alice, widget):
    # A widget conversation isn't the admin's own dashboard conversation…
    url = f"{CONVERSATIONS}/{widget['conversation']}/messages/{widget['answer']}/feedback"
    assert client.put(url, headers=alice, json={"rating": "up"}).status_code == 404
