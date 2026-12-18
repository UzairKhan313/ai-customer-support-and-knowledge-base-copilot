import uuid
from datetime import UTC, datetime

import pytest

from app.models.conversation import (
    Conversation,
    ConversationChannel,
    Message,
    MessageRole,
    UnansweredReason,
)
from app.models.feedback import Feedback, FeedbackRating

ANALYTICS = "/api/v1/analytics"
DECEMBER = {"start": "2026-12-01", "end": "2026-12-07"}


def _at(day: int, hour: int = 10) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=UTC)


def _headers(client, auth_headers, email: str) -> dict[str, str]:
    headers = auth_headers(email)
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


@pytest.fixture
def alice(client, auth_headers):
    return _headers(client, auth_headers, "alice@test.com")


def _seed(run_in_db, org_id: str, user_id: str | None, channel, exchanges) -> str:
    """One conversation; `exchanges` = (when, question, answer, reason, rating, comment)."""

    async def work(db):
        organization_id = uuid.UUID(org_id)
        conversation = Conversation(
            organization_id=organization_id,
            user_id=uuid.UUID(user_id) if user_id else None,
            channel=channel,
            visitor_id="visitor_1" if channel == ConversationChannel.WIDGET else None,
            title=exchanges[0][1],
            created_at=exchanges[0][0],
            last_message_at=exchanges[-1][0],
        )
        db.add(conversation)
        await db.flush()
        for when, question, answer, reason, rating, comment in exchanges:
            db.add(
                Message(
                    conversation_id=conversation.id,
                    organization_id=organization_id,
                    role=MessageRole.USER,
                    content=question,
                    created_at=when,
                )
            )
            reply = Message(
                conversation_id=conversation.id,
                organization_id=organization_id,
                role=MessageRole.ASSISTANT,
                content=answer,
                latency_ms=1000,
                is_unanswered=reason is not None,
                unanswered_reason=reason,
                created_at=when.replace(second=5),
            )
            db.add(reply)
            await db.flush()
            if rating:
                db.add(
                    Feedback(
                        organization_id=organization_id,
                        message_id=reply.id,
                        rating=rating,
                        comment=comment,
                    )
                )
        await db.commit()
        return str(conversation.id)

    return run_in_db(work)


@pytest.fixture
def data(client, alice, auth_headers, run_in_db) -> dict:
    """
    Dec 1–7: a dashboard chat (2 exchanges) and a website chat (2 exchanges).
    Outside the range: one website exchange on Dec 20. Another organization: one exchange.
    """
    org = alice["X-Organization-Id"]
    user = client.get("/api/v1/auth/me", headers=alice).json()["id"]
    up, down = FeedbackRating.UP, FeedbackRating.DOWN
    dashboard = _seed(
        run_in_db,
        org,
        user,
        ConversationChannel.DASHBOARD,
        [
            (_at(1), "Return policy?", "Within 30 days [1].", None, up, None),
            (
                _at(2),
                "Do you ship to Mars?",
                "I don't know.",
                UnansweredReason.NO_ANSWER,
                None,
                None,
            ),
        ],
    )
    website = _seed(
        run_in_db,
        org,
        None,
        ConversationChannel.WIDGET,
        [
            (_at(3), "Warranty?", "Two years [1].", UnansweredReason.THUMBS_DOWN, down, "Wrong"),
            (_at(3, 11), "Gift cards?", "Maybe [1].", UnansweredReason.LOW_CONFIDENCE, None, None),
        ],
    )
    _seed(
        run_in_db,
        org,
        None,
        ConversationChannel.WIDGET,
        [(_at(20), "Late question", "I don't know.", UnansweredReason.NO_ANSWER, None, None)],
    )
    bob = _headers(client, auth_headers, "bob@test.com")
    _seed(
        run_in_db,
        bob["X-Organization-Id"],
        None,
        ConversationChannel.WIDGET,
        [(_at(2), "Bob's question", "I don't know.", UnansweredReason.NO_ANSWER, None, None)],
    )
    return {"dashboard": dashboard, "website": website, "bob": bob}


# ---------- overview ----------


def test_overview_counts_the_period(client, alice, data):
    overview = client.get(f"{ANALYTICS}/overview", headers=alice, params=DECEMBER).json()

    assert overview["conversations"] == 2  # the Dec 20 one and Bob's are left out
    assert overview["questions"] == overview["answers"] == 4
    assert overview["unanswered"] == 3
    assert overview["unanswered_by_reason"] == {
        "no_answer": 1,
        "low_confidence": 1,
        "thumbs_down": 1,
    }
    assert overview["unanswered_rate"] == 0.75
    assert overview["ratings"] == {"up": 1, "down": 1}
    assert overview["feedback_rate"] == 0.5  # 2 of 4 answers were rated
    assert overview["positive_rate"] == 0.5
    assert overview["avg_answer_ms"] == 1000


def test_overview_by_channel(client, alice, data):
    params = {**DECEMBER, "channel": "widget"}

    overview = client.get(f"{ANALYTICS}/overview", headers=alice, params=params).json()

    assert overview["conversations"] == 1
    assert overview["questions"] == 2
    assert overview["unanswered"] == 2


def test_empty_period_has_no_rates(client, alice, data):
    params = {"start": "2025-01-01", "end": "2025-01-31"}

    overview = client.get(f"{ANALYTICS}/overview", headers=alice, params=params).json()

    assert overview["answers"] == 0
    assert overview["unanswered_rate"] is None  # not 0 %: there's nothing to measure
    assert overview["positive_rate"] is None


def test_default_period_is_the_last_30_days(client, alice):
    overview = client.get(f"{ANALYTICS}/overview", headers=alice).json()

    start, end = (datetime.fromisoformat(overview[key]) for key in ("start", "end"))
    assert (end - start).days == 29


@pytest.mark.parametrize(
    "params",
    [
        {"tz": "Mars/Olympus_Mons"},
        {"start": "2026-12-07", "end": "2026-12-01"},
        {"start": "2024-01-01", "end": "2026-12-01"},
        {"channel": "email"},
    ],
)
def test_bad_periods_are_rejected(client, alice, params):
    assert client.get(f"{ANALYTICS}/overview", headers=alice, params=params).status_code == 422


def test_analytics_need_a_member(client, data):
    assert client.get(f"{ANALYTICS}/overview", params=DECEMBER).status_code == 401


# ---------- per day ----------


def test_timeseries_has_every_day(client, alice, data):
    days = client.get(f"{ANALYTICS}/timeseries", headers=alice, params=DECEMBER).json()

    assert [d["day"] for d in days] == [f"2026-12-0{n}" for n in range(1, 8)]
    assert [d["questions"] for d in days] == [1, 1, 2, 0, 0, 0, 0]
    assert [d["unanswered"] for d in days] == [0, 1, 2, 0, 0, 0, 0]


def test_days_follow_the_viewers_time_zone(client, alice, run_in_db):
    org = alice["X-Organization-Id"]
    # 21:00 UTC on Dec 1 is already 02:00 on Dec 2 in Karachi (UTC+5)
    _seed(
        run_in_db,
        org,
        None,
        ConversationChannel.WIDGET,
        [(_at(1, 21), "Late night?", "Yes [1].", None, None, None)],
    )

    utc = client.get(f"{ANALYTICS}/timeseries", headers=alice, params=DECEMBER).json()
    karachi = client.get(
        f"{ANALYTICS}/timeseries", headers=alice, params={**DECEMBER, "tz": "Asia/Karachi"}
    ).json()

    assert utc[0]["questions"] == 1 and utc[1]["questions"] == 0
    assert karachi[0]["questions"] == 0 and karachi[1]["questions"] == 1


# ---------- unanswered questions ----------


def test_unanswered_questions_newest_first(client, alice, data):
    page = client.get(f"{ANALYTICS}/unanswered", headers=alice, params=DECEMBER).json()

    assert page["total"] == 3
    assert [item["question"] for item in page["items"]] == [
        "Gift cards?",
        "Warranty?",
        "Do you ship to Mars?",
    ]
    warranty = page["items"][1]
    assert warranty["reason"] == "thumbs_down"
    assert warranty["rating"] == "down" and warranty["comment"] == "Wrong"
    assert warranty["answer"] == "Two years [1]."
    assert all(item["can_open"] for item in page["items"])  # website chat + Alice's own


def test_unanswered_by_reason_and_pages(client, alice, data):
    params = {**DECEMBER, "reason": "no_answer"}
    page = client.get(f"{ANALYTICS}/unanswered", headers=alice, params=params).json()
    assert [item["question"] for item in page["items"]] == ["Do you ship to Mars?"]

    params = {**DECEMBER, "limit": 2, "offset": 2}
    page = client.get(f"{ANALYTICS}/unanswered", headers=alice, params=params).json()
    assert page["total"] == 3 and len(page["items"]) == 1


def test_teammates_cannot_open_each_others_dashboard_chats(
    client, alice, data, auth_headers, add_member
):
    carol = auth_headers("carol@test.com")
    add_member("carol@test.com", alice["X-Organization-Id"], "member")
    carol["X-Organization-Id"] = alice["X-Organization-Id"]

    page = client.get(f"{ANALYTICS}/unanswered", headers=carol, params=DECEMBER).json()

    can_open = {item["question"]: item["can_open"] for item in page["items"]}
    assert can_open == {"Gift cards?": True, "Warranty?": True, "Do you ship to Mars?": False}


# ---------- conversations browser ----------


def test_browser_lists_website_conversations_only(client, alice, data):
    page = client.get(f"{ANALYTICS}/conversations", headers=alice).json()

    assert page["total"] == 2  # Dec 3 + Dec 20; the dashboard chat is personal
    newest, older = page["items"]
    assert newest["title"] == "Late question"
    assert older["questions"] == 2 and older["unanswered"] == 2
    assert older["assistant_name"] is None  # seeded without an assistant


def test_browser_can_show_only_chats_with_problems(client, alice, data, run_in_db):
    _seed(
        run_in_db,
        alice["X-Organization-Id"],
        None,
        ConversationChannel.WIDGET,
        [(_at(4), "All good?", "Yes [1].", None, None, None)],
    )

    page = client.get(
        f"{ANALYTICS}/conversations", headers=alice, params={"unanswered_only": True}
    ).json()

    assert page["total"] == 2
    assert "All good?" not in [item["title"] for item in page["items"]]


def test_reading_a_website_conversation(client, alice, data):
    detail = client.get(f"{ANALYTICS}/conversations/{data['website']}", headers=alice).json()

    assert detail["conversation"]["title"] == "Warranty?"
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant", "user", "assistant"]
    assert detail["messages"][1]["feedback"]["comment"] == "Wrong"
    assert detail["messages"][3]["unanswered_reason"] == "low_confidence"


def test_dashboard_and_other_organizations_chats_are_not_browsable(client, alice, data):
    assert (
        client.get(f"{ANALYTICS}/conversations/{data['dashboard']}", headers=alice).status_code
        == 404
    )
    assert (
        client.get(f"{ANALYTICS}/conversations/{data['website']}", headers=data["bob"]).status_code
        == 404
    )
