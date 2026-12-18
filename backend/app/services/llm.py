"""
M31: one interface for every LLM call in the app.

Groq is tried first, Gemini second. Both speak OpenAI's chat-completions format, so the
official `openai` SDK talks to both: we only change base_url, key and model.
- Retries with backoff on 429/5xx/timeouts: built into the SDK (max_retries, honours retry-after).
- Fallback to the next provider: ours, below.
"""

import logging
import time
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from openai import APIError, AsyncOpenAI

from app.core.config import Settings, settings
from app.core.tracing import trace_llm_client

logger = logging.getLogger(__name__)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"

Message = dict[str, str]  # {"role": "system" | "user" | "assistant", "content": "..."}


class LLMError(Exception):
    """No provider could answer. str(error) is safe to log, not meant for end users."""


class EmptyResponseError(LLMError):
    """The provider answered with no text (e.g. the token limit was used up by reasoning)."""


@dataclass(frozen=True)
class LLMProvider:
    name: str  # "groq" / "gemini": for logs and analytics
    model: str
    client: AsyncOpenAI
    # Provider-specific request fields, e.g. {"reasoning_effort": "low"}
    extra_body: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    latency_ms: int


class LLMService:
    def __init__(self, providers: Sequence[LLMProvider]) -> None:
        self.providers = list(providers)

    def _require_providers(self) -> None:
        if not self.providers:
            raise LLMError("No LLM provider configured: set GROQ_API_KEY and/or GEMINI_API_KEY")

    async def complete(
        self, messages: list[Message], *, temperature: float = 0.2, max_tokens: int = 1024
    ) -> LLMResponse:
        """Whole answer at once. Tries each provider in order until one answers."""
        self._require_providers()
        errors: list[str] = []
        for provider in self.providers:
            started = time.perf_counter()
            try:
                response = await provider.client.chat.completions.create(
                    model=provider.model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    extra_body=provider.extra_body or None,
                )
                text = (response.choices[0].message.content or "").strip()
                if not text:
                    raise EmptyResponseError(f"{provider.name} returned an empty answer")
            except (APIError, EmptyResponseError) as error:
                logger.warning("LLM provider %s failed: %s", provider.name, error)
                errors.append(f"{provider.name}: {error}")
                continue

            usage = response.usage
            return LLMResponse(
                text=text,
                provider=provider.name,
                model=provider.model,
                prompt_tokens=usage.prompt_tokens if usage else None,
                completion_tokens=usage.completion_tokens if usage else None,
                latency_ms=round((time.perf_counter() - started) * 1000),
            )
        raise LLMError("All LLM providers failed: " + " | ".join(errors))

    async def stream(
        self,
        messages: list[Message],
        *,
        temperature: float = 0.2,
        max_tokens: int = 1024,
        on_start: Callable[[str, str], None] | None = None,
    ) -> AsyncIterator[str]:
        """
        Answer piece by piece (for live typing in the chat, M35).
        Falls back only BEFORE the first piece: once text reached the user, switching
        providers would show a mix of two different answers, so a later failure is raised.
        `on_start(provider, model)` is called once, when a provider starts answering.
        """
        self._require_providers()
        errors: list[str] = []
        for provider in self.providers:
            sent_anything = False
            try:
                chunks = await provider.client.chat.completions.create(
                    model=provider.model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    stream=True,
                    extra_body=provider.extra_body or None,
                )
                async for chunk in chunks:
                    if not chunk.choices:
                        continue  # e.g. a final usage-only chunk
                    piece = chunk.choices[0].delta.content
                    if piece:
                        if not sent_anything and on_start:
                            on_start(provider.name, provider.model)
                        sent_anything = True
                        yield piece
            except APIError as error:
                if sent_anything:
                    raise LLMError(f"{provider.name} failed mid-answer: {error}") from error
                logger.warning("LLM provider %s failed: %s", provider.name, error)
                errors.append(f"{provider.name}: {error}")
                continue
            if sent_anything:
                return
            errors.append(f"{provider.name}: empty answer")
        raise LLMError("All LLM providers failed: " + " | ".join(errors))


def build_providers(config: Settings) -> list[LLMProvider]:
    """Providers in fallback order. One without an API key is skipped (= disabled)."""
    options = {"timeout": config.llm_timeout_seconds, "max_retries": config.llm_max_retries}
    providers: list[LLMProvider] = []
    if config.groq_api_key:
        providers.append(
            LLMProvider(
                name="groq",
                model=config.groq_model,
                client=trace_llm_client(
                    AsyncOpenAI(api_key=config.groq_api_key, base_url=GROQ_BASE_URL, **options),
                    "groq",
                    config,
                ),
                # gpt-oss models "think" before answering: keep it short, don't send it back
                extra_body={
                    "reasoning_effort": config.groq_reasoning_effort,
                    "include_reasoning": False,
                },
            )
        )
    if config.gemini_api_key:
        providers.append(
            LLMProvider(
                name="gemini",
                model=config.gemini_model,
                client=trace_llm_client(
                    AsyncOpenAI(api_key=config.gemini_api_key, base_url=GEMINI_BASE_URL, **options),
                    "gemini",
                    config,
                ),
                extra_body={"reasoning_effort": config.gemini_reasoning_effort},
            )
        )
    return providers


@lru_cache
def get_llm_service() -> LLMService:
    """One shared service (and HTTP connection pool) per process."""
    return LLMService(build_providers(settings))
