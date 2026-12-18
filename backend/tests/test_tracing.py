"""Optional LangSmith tracing: off unless switched on, and never sends connections/secrets."""

import asyncio
from unittest.mock import MagicMock

import langsmith
import pytest
from langsmith import tracing_context
from openai import AsyncOpenAI

from app.core.config import Settings
from app.core.tracing import configure_tracing, trace_llm_client, traceable, tracing_enabled
from app.services.llm import build_providers


def _settings(**values) -> Settings:
    return Settings(groq_api_key="gsk_test", gemini_api_key="", **values)


@pytest.fixture(autouse=True)
def _tracing_off_afterwards():
    yield
    langsmith.configure(enabled=False, client=None)


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({}, False),  # the default
        ({"langsmith_tracing": True}, False),  # switched on, but no key
        ({"langsmith_api_key": "lsv2_test"}, False),  # a key, but not switched on
        ({"langsmith_tracing": True, "langsmith_api_key": "lsv2_test"}, True),
    ],
)
def test_tracing_needs_the_switch_and_a_key(values, expected):
    assert tracing_enabled(_settings(**values)) is expected


def test_llm_clients_are_untouched_while_tracing_is_off():
    client = AsyncOpenAI(api_key="test", base_url="http://localhost:1")
    create = client.chat.completions.create

    assert trace_llm_client(client, "groq", _settings()).chat.completions.create == create


def test_llm_clients_are_traced_when_on():
    config = _settings(langsmith_tracing=True, langsmith_api_key="lsv2_test")
    client = AsyncOpenAI(api_key="test", base_url="http://localhost:1")
    create = client.chat.completions.create

    [provider] = build_providers(config)

    assert provider.name == "groq"
    assert trace_llm_client(client, "groq", config).chat.completions.create != create


def test_our_settings_decide_not_the_machines(monkeypatch):
    # A LANGSMITH_TRACING left on the machine must not start sending data
    monkeypatch.setenv("LANGSMITH_TRACING", "true")

    configure_tracing(_settings())

    assert langsmith.utils.tracing_is_enabled() is False


def test_a_traced_step_never_sends_connections():
    client = MagicMock(spec=langsmith.Client)  # records what would be sent

    @traceable("search")
    async def search(db, question: str, *, embedder=None) -> dict:
        return {"found": question.upper()}

    with tracing_context(enabled=True, client=client):
        result = asyncio.run(search(object(), "returns?", embedder=object()))

    assert result == {"found": "RETURNS?"}
    run = client.create_run.call_args.kwargs
    assert run["name"] == "search"
    assert run["inputs"] == {"question": "returns?"}  # no db, no embedder
