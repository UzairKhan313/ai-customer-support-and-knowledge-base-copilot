import asyncio
import json
import uuid

import pytest

from app.core.config import settings
from app.core.rate_limit import RedisRateLimiter, get_rate_limiter
from app.main import app
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.models.membership import MemberRole
from app.models.retrieval_log import RetrievalLog
from app.services.embeddings import EMBEDDING_DIMENSIONS
from app.services.llm import LLMResponse
from app.utils.domains import host_is_allowed

ASSISTANTS = "/api/v1/assistants"
PUBLIC = "/api/v1/public"
SHOP = "https://techstore.com"
FRONTEND = settings.frontend_url


def _headers(client, auth_headers, email: str) -> dict[str, str]:
    headers = auth_headers(email)
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


@pytest.fixture
def alice(client, auth_headers):
    return _headers(client, auth_headers, "alice@test.com")


@pytest.fixture
def assistant(client, alice) -> dict:
    return client.get(ASSISTANTS, headers=alice).json()[0]  # the default "Copilot"


def _key(client, alice, assistant) -> dict:
    response = client.get(f"{ASSISTANTS}/{assistant['id']}/api-key", headers=alice)
    assert response.status_code == 200
    return response.json()


def _allow(client, alice, assistant, domains: list[str]) -> str:
    url = f"{ASSISTANTS}/{assistant['id']}/api-key/allowed-domains"
    response = client.put(url, headers=alice, json={"allowed_domains": domains})
    assert response.status_code == 200, response.text
    return response.json()["public_key"]


def _widget(key: str, origin: str | None = SHOP, parent: str | None = None) -> dict:
    headers = {"X-Widget-Key": key}
    if origin:
        headers["Origin"] = origin
    if parent:
        headers["X-Embed-Parent"] = parent
    return headers


# ---------- M45: managing keys ----------


def test_every_assistant_has_a_public_key(client, alice, assistant):
    key = _key(client, alice, assistant)

    assert key["public_key"].startswith("pk_") and len(key["public_key"]) > 30
    assert key["allowed_domains"] == []  # no website until an admin adds one

    created = client.post(
        ASSISTANTS, headers=alice, json={"name": "Max", "welcome_message": "Hi!"}
    ).json()
    assert _key(client, alice, created)["public_key"] != key["public_key"]


def test_allowed_domains_are_cleaned_up(client, alice, assistant):
    url = f"{ASSISTANTS}/{assistant['id']}/api-key/allowed-domains"
    body = {"allowed_domains": ["https://www.TechStore.com/help", "techstore.com", "techstore.com"]}

    response = client.put(url, headers=alice, json=body)

    assert response.json()["allowed_domains"] == ["www.techstore.com", "techstore.com"]


@pytest.mark.parametrize(
    "domains", [["not a website"], ["*.com"], [""], [f"site{n}.com" for n in range(21)]]
)
def test_invalid_domains_are_rejected(client, alice, assistant, domains):
    url = f"{ASSISTANTS}/{assistant['id']}/api-key/allowed-domains"

    assert client.put(url, headers=alice, json={"allowed_domains": domains}).status_code == 422


def test_regenerating_the_key_retires_the_old_one(client, alice, assistant):
    old_key = _allow(client, alice, assistant, ["techstore.com"])

    response = client.post(f"{ASSISTANTS}/{assistant['id']}/api-key/regenerate", headers=alice)

    new_key = response.json()["public_key"]
    assert new_key != old_key
    assert response.json()["allowed_domains"] == ["techstore.com"]  # kept
    assert client.get(f"{PUBLIC}/assistant", headers=_widget(old_key)).status_code == 401
    assert client.get(f"{PUBLIC}/assistant", headers=_widget(new_key)).status_code == 200


def test_members_see_the_key_but_only_admins_change_it(
    client, alice, assistant, auth_headers, add_member
):
    member = auth_headers("bob@test.com")
    add_member("bob@test.com", alice["X-Organization-Id"], MemberRole.MEMBER)
    member["X-Organization-Id"] = alice["X-Organization-Id"]
    base = f"{ASSISTANTS}/{assistant['id']}/api-key"

    assert client.get(base, headers=member).status_code == 200
    assert client.post(f"{base}/regenerate", headers=member).status_code == 403
    body = {"allowed_domains": ["evil.com"]}
    assert client.put(f"{base}/allowed-domains", headers=member, json=body).status_code == 403


def test_other_organizations_keys_are_invisible(client, alice, assistant, auth_headers):
    bob = _headers(client, auth_headers, "bob@test.com")

    assert client.get(f"{ASSISTANTS}/{assistant['id']}/api-key", headers=bob).status_code == 404


# ---------- M45: which websites may use the key ----------


def test_host_matching():
    assert host_is_allowed("techstore.com", ["techstore.com"])
    assert not host_is_allowed("www.techstore.com", ["techstore.com"])  # exact, by design
    assert host_is_allowed("help.techstore.com", ["*.techstore.com"])
    assert host_is_allowed("techstore.com", ["*.techstore.com"])
    assert not host_is_allowed("eviltechstore.com", ["*.techstore.com"])
    assert not host_is_allowed("techstore.com.evil.io", ["techstore.com"])


@pytest.mark.parametrize(
    ("origin", "parent", "expected"),
    [
        (SHOP, None, 200),  # the website calls the API itself
        ("https://evil.com", None, 403),  # another website
        (None, None, 403),  # no Origin: not a browser on a website
        (FRONTEND, SHOP, 200),  # our embed page, framed on the shop
        (FRONTEND, "https://evil.com", 403),  # our embed page, framed on another site
        (FRONTEND, "unknown", 403),  # framed, but the site couldn't be told
        (FRONTEND, None, 200),  # our embed page opened directly on our own domain
    ],
)
def test_only_allowed_websites_can_use_the_key(client, alice, assistant, origin, parent, expected):
    key = _allow(client, alice, assistant, ["techstore.com"])

    response = client.get(f"{PUBLIC}/assistant", headers=_widget(key, origin, parent))

    assert response.status_code == expected


def test_missing_or_wrong_key(client):
    assert client.get(f"{PUBLIC}/assistant", headers={"Origin": SHOP}).status_code == 401
    assert client.get(f"{PUBLIC}/assistant", headers=_widget("pk_nope")).status_code == 401


def test_widget_config_shows_only_public_settings(client, alice, assistant):
    key = _allow(client, alice, assistant, ["techstore.com"])

    config = client.get(f"{PUBLIC}/assistant", headers=_widget(key)).json()

    assert set(config) == {"id", "name", "welcome_message", "theme_color", "avatar"}
    assert config["name"] == "Copilot"  # no instructions, no organization details


# ---------- M46: the public chat ----------


def _axis(position: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[position] = 1.0
    return vector


class FakeEmbedder:
    async def aembed_query(self, query: str) -> list[float]:
        return _axis(0)


class FakeLLM:
    def __init__(self) -> None:
        self.prompts: list[list[dict]] = []

    async def complete(self, messages, **options) -> LLMResponse:
        return LLMResponse("Within 30 days [1].", "fake", "fake-model", 10, 5, 1)

    async def stream(self, messages, *, on_start=None, **options):
        self.prompts.append(messages)
        if on_start:
            on_start("fake", "fake-model")
        yield "Within 30 days [1]."


class MemoryRateLimiter:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    async def hit(self, key: str, limit: int) -> int | None:
        self.counts[key] = self.counts.get(key, 0) + 1
        return 42 if self.counts[key] > limit else None


@pytest.fixture
def shop(client, alice, assistant, run_in_db, monkeypatch) -> dict:
    """The default assistant on techstore.com, with one document, fake models and limiter."""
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
                content="Items can be returned within 30 days.",
                token_count=8,
                embedding=_axis(0),
            )
        )
        await db.commit()

    run_in_db(work)
    llm, limiter = FakeLLM(), MemoryRateLimiter()
    monkeypatch.setattr("app.retrieval.pipeline.get_embedding_service", lambda: FakeEmbedder())
    monkeypatch.setattr("app.rag.answer.get_llm_service", lambda: llm)
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    key = _allow(client, alice, assistant, ["techstore.com"])
    return {"key": key, "headers": _widget(key), "llm": llm, "limiter": limiter}


def _ask(client, headers, question: str, visitor: str = "visitor-123", conversation=None):
    body = {"question": question, "visitor_id": visitor, "conversation_id": conversation}
    with client.stream("POST", f"{PUBLIC}/chat/stream", headers=headers, json=body) as response:
        status = response.status_code
        text = "".join(response.iter_text())
    events = {}
    for block in text.split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in lines:
            events[lines["event"]] = json.loads(lines["data"])
    return status, events


def test_a_visitor_chats_without_logging_in(client, alice, shop, run_in_db):
    status, events = _ask(client, shop["headers"], "Can I return it?")

    assert status == 200
    assert events["done"]["content"] == "Within 30 days [1]."
    assert events["citations"][0]["document_title"] == "Return Policy"
    conversation_id = events["start"]["conversation_id"]

    async def work(db):
        from app.models.conversation import Conversation

        conversation = await db.get(Conversation, uuid.UUID(conversation_id))
        logs = (await db.execute(RetrievalLog.__table__.select())).all()
        return conversation, logs

    conversation, logs = run_in_db(work)
    assert conversation.channel == "widget"
    assert conversation.user_id is None and conversation.visitor_id == "visitor-123"
    assert len(logs) == 1  # widget answers are traced too (M42)
    # Widget conversations don't appear in a team member's dashboard chat list
    assert client.get("/api/v1/conversations", headers=alice).json() == []


def test_the_visitor_continues_and_reloads_the_conversation(client, shop):
    _, first = _ask(client, shop["headers"], "Can I return it?")
    conversation_id = first["start"]["conversation_id"]

    status, _ = _ask(client, shop["headers"], "And laptops?", conversation=conversation_id)
    response = client.get(
        f"{PUBLIC}/conversations/{conversation_id}/messages",
        headers=shop["headers"],
        params={"visitor_id": "visitor-123"},
    )

    assert status == 200
    messages = response.json()
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]
    assert set(messages[0]) == {"id", "role", "content", "citations", "created_at", "feedback"}
    assert "provider" not in messages[1]  # no internal details for visitors


def test_visitors_cant_see_each_others_conversations(client, shop):
    _, first = _ask(client, shop["headers"], "Can I return it?")
    conversation_id = first["start"]["conversation_id"]

    status, _ = _ask(
        client, shop["headers"], "Hi", visitor="stranger-999", conversation=conversation_id
    )
    response = client.get(
        f"{PUBLIC}/conversations/{conversation_id}/messages",
        headers=shop["headers"],
        params={"visitor_id": "stranger-999"},
    )

    assert status == 404
    assert response.status_code == 404


def test_another_assistants_key_cant_reach_the_conversation(client, alice, shop):
    _, first = _ask(client, shop["headers"], "Can I return it?")
    other = client.post(
        ASSISTANTS, headers=alice, json={"name": "Sales", "welcome_message": "Hi!"}
    ).json()
    other_key = _allow(client, alice, other, ["techstore.com"])

    response = client.get(
        f"{PUBLIC}/conversations/{first['start']['conversation_id']}/messages",
        headers=_widget(other_key),
        params={"visitor_id": "visitor-123"},
    )

    assert response.status_code == 404


def test_disallowed_website_gets_a_real_403_before_streaming(client, shop):
    status, events = _ask(client, _widget(shop["key"], "https://evil.com"), "Hi")

    assert status == 403
    assert events == {}  # nothing streamed, nothing saved


def test_too_many_messages_get_a_429(client, shop, monkeypatch):
    monkeypatch.setattr(settings, "widget_rate_limit_per_visitor", 2)

    statuses = [_ask(client, shop["headers"], f"Question {n}?")[0] for n in range(3)]

    assert statuses == [200, 200, 429]
    body = {"question": "Again?", "visitor_id": "visitor-123"}
    response = client.post(f"{PUBLIC}/chat/stream", headers=shop["headers"], json=body)
    assert response.headers["Retry-After"] == "42"
    assert "wait" in response.json()["detail"]


def test_new_visitor_ids_dont_escape_the_ip_limit(client, shop, monkeypatch):
    monkeypatch.setattr(settings, "widget_rate_limit_per_ip", 2)

    statuses = [
        _ask(client, shop["headers"], "Hi?", visitor=f"visitor-{n:04d}")[0] for n in range(3)
    ]

    assert statuses == [200, 200, 429]


@pytest.mark.parametrize(
    "visitor", ["short", "has spaces in it", "x" * 65, "<script>alert</script>"]
)
def test_visitor_ids_are_validated(client, shop, visitor):
    assert _ask(client, shop["headers"], "Hi?", visitor=visitor)[0] == 422


def test_rate_limiter_allows_requests_when_redis_is_down(monkeypatch):
    # Fail open: a Redis outage mustn't take every website's chat down
    monkeypatch.setattr("app.core.rate_limit.get_redis", lambda: None)

    assert asyncio.run(RedisRateLimiter().hit("rl:test", 1)) is None
