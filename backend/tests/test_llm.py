import asyncio
import json

import httpx2
import pytest
from openai import AsyncOpenAI

from app.core.config import Settings
from app.services.llm import (
    GEMINI_BASE_URL,
    GROQ_BASE_URL,
    LLMError,
    LLMProvider,
    LLMService,
    build_providers,
)

MESSAGES = [{"role": "user", "content": "What is the refund window?"}]


def _completion(text: str) -> dict:
    return {
        "id": "test",
        "object": "chat.completion",
        "created": 0,
        "model": "test-model",
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}
        ],
        "usage": {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17},
    }


def _sse(pieces: list[str]) -> bytes:
    """A streamed answer in Server-Sent Events format, as the providers send it."""
    events = [
        {
            "id": "test",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": "test-model",
            "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}],
        }
        for piece in pieces
    ]
    body = "".join(f"data: {json.dumps(event)}\n\n" for event in events) + "data: [DONE]\n\n"
    return body.encode()


class FakeApi:
    """Plays one provider's HTTP API. Records the JSON bodies it received."""

    def __init__(self, *, status: int = 200, text: str = "", pieces: list[str] | None = None):
        self.status, self.text, self.pieces = status, text, pieces
        self.requests: list[dict] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if self.status != 200:
            return httpx2.Response(self.status, json={"error": {"message": "rate limited"}})
        if body.get("stream"):
            return httpx2.Response(
                200, content=_sse(self.pieces or []), headers={"content-type": "text/event-stream"}
            )
        return httpx2.Response(200, json=_completion(self.text))


def _provider(name: str, api: FakeApi, **extra_body) -> LLMProvider:
    client = AsyncOpenAI(
        api_key="test-key",
        base_url="https://llm.test/v1",
        max_retries=0,  # no backoff sleeps in tests
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(api.handle)),
    )
    return LLMProvider(name=name, model=f"{name}-model", client=client, extra_body=extra_body)


def _collect(stream) -> list[str]:
    async def run() -> list[str]:
        return [piece async for piece in stream]

    return asyncio.run(run())


# ---------- complete() ----------


def test_complete_uses_primary_provider():
    groq, gemini = FakeApi(text="30 days."), FakeApi(text="unused")
    service = LLMService([_provider("groq", groq), _provider("gemini", gemini)])

    response = asyncio.run(service.complete(MESSAGES))

    assert response.text == "30 days."
    assert (response.provider, response.model) == ("groq", "groq-model")
    assert (response.prompt_tokens, response.completion_tokens) == (12, 5)
    assert gemini.requests == []  # fallback never needed


def test_complete_falls_back_when_primary_is_rate_limited():
    groq, gemini = FakeApi(status=429), FakeApi(text="30 days.")
    service = LLMService([_provider("groq", groq), _provider("gemini", gemini)])

    response = asyncio.run(service.complete(MESSAGES))

    assert response.provider == "gemini"
    assert response.text == "30 days."
    assert len(groq.requests) == 1


def test_complete_falls_back_on_empty_answer():
    service = LLMService(
        [_provider("groq", FakeApi(text="   ")), _provider("gemini", FakeApi(text="Answer"))]
    )
    assert asyncio.run(service.complete(MESSAGES)).provider == "gemini"


def test_complete_raises_when_every_provider_fails():
    service = LLMService(
        [_provider("groq", FakeApi(status=500)), _provider("gemini", FakeApi(status=503))]
    )
    with pytest.raises(LLMError, match="All LLM providers failed"):
        asyncio.run(service.complete(MESSAGES))


def test_no_provider_configured():
    with pytest.raises(LLMError, match="No LLM provider configured"):
        asyncio.run(LLMService([]).complete(MESSAGES))


def test_request_contains_model_settings_and_provider_options():
    groq = FakeApi(text="ok")
    service = LLMService([_provider("groq", groq, reasoning_effort="low")])

    asyncio.run(service.complete(MESSAGES, temperature=0.1, max_tokens=300))

    sent = groq.requests[0]
    assert sent["model"] == "groq-model"
    assert sent["messages"] == MESSAGES
    assert (sent["temperature"], sent["max_tokens"]) == (0.1, 300)
    assert sent["reasoning_effort"] == "low"


# ---------- stream() ----------


def test_stream_yields_pieces_in_order():
    groq = FakeApi(pieces=["Refunds ", "within ", "30 days."])
    service = LLMService([_provider("groq", groq)])

    assert _collect(service.stream(MESSAGES)) == ["Refunds ", "within ", "30 days."]
    assert groq.requests[0]["stream"] is True


def test_stream_reports_which_provider_answers():
    started: list[tuple[str, str]] = []
    service = LLMService(
        [_provider("groq", FakeApi(status=429)), _provider("gemini", FakeApi(pieces=["Hi"]))]
    )

    _collect(service.stream(MESSAGES, on_start=lambda name, model: started.append((name, model))))

    assert started == [("gemini", "gemini-model")]  # once, and only for the provider that answered


def test_stream_falls_back_before_first_piece():
    gemini = FakeApi(pieces=["From ", "Gemini"])
    service = LLMService([_provider("groq", FakeApi(status=429)), _provider("gemini", gemini)])

    assert "".join(_collect(service.stream(MESSAGES))) == "From Gemini"


def test_stream_raises_when_every_provider_fails():
    service = LLMService([_provider("groq", FakeApi(status=429))])
    with pytest.raises(LLMError):
        _collect(service.stream(MESSAGES))


# ---------- configuration ----------


def _settings(**values) -> Settings:
    base = {"database_url": "postgresql+asyncpg://x", "jwt_secret_key": "x", "s3_access_key": "x"}
    return Settings(_env_file=None, s3_secret_key="x", **base, **values)


def test_providers_without_a_key_are_disabled():
    only_gemini = build_providers(_settings(groq_api_key="", gemini_api_key="g-key"))
    assert [provider.name for provider in only_gemini] == ["gemini"]

    both = build_providers(_settings(groq_api_key="q-key", gemini_api_key="g-key"))
    assert [provider.name for provider in both] == ["groq", "gemini"]  # fallback order
    assert str(both[0].client.base_url).rstrip("/") == GROQ_BASE_URL
    assert str(both[1].client.base_url).rstrip("/") == GEMINI_BASE_URL.rstrip("/")
    assert both[0].extra_body["reasoning_effort"] == "low"
