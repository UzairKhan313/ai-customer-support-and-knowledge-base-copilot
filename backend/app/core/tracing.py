"""
Optional LangSmith tracing: see every LLM call (exact prompt, answer, tokens, time, errors)
and every search, in LangSmith's UI. Handy to debug what the model really received.

Off by default. On only with LANGSMITH_TRACING=true AND a LANGSMITH_API_KEY in .env.
When off, nothing is sent and the wrappers below change nothing.

Sending happens in a background thread: if LangSmith is slow or down, answers are not
delayed and nothing fails (the SDK only logs a warning).
"""

import logging
from collections.abc import Callable
from typing import Any, TypeVar

import langsmith
from langsmith import traceable as _traceable
from langsmith.wrappers import wrap_openai
from openai import AsyncOpenAI

from app.core.config import Settings, settings

logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable[..., Any])


def tracing_enabled(config: Settings = settings) -> bool:
    return config.langsmith_tracing and bool(config.langsmith_api_key)


def configure_tracing(config: Settings = settings) -> None:
    """
    Call once at startup (API and worker). Our .env decides, not a LANGSMITH_* variable that
    happens to be set on the machine: tracing is explicitly switched on or off here.
    """
    if not tracing_enabled(config):
        langsmith.configure(enabled=False)
        if config.langsmith_tracing:
            logger.warning("LANGSMITH_TRACING is on but LANGSMITH_API_KEY is empty: not tracing")
        return
    langsmith.configure(
        enabled=True,
        client=langsmith.Client(
            api_key=config.langsmith_api_key, api_url=config.langsmith_endpoint
        ),
        project_name=config.langsmith_project,
        tags=[config.app_env],
    )
    logger.info("LangSmith tracing on (project %r)", config.langsmith_project)


def trace_llm_client(
    client: AsyncOpenAI, provider: str, config: Settings = settings
) -> AsyncOpenAI:
    """Each chat completion becomes a trace step, named after the provider (groq / gemini)."""
    if not tracing_enabled(config):
        return client
    return wrap_openai(client, chat_name=f"llm:{provider}")


# Arguments that are connections or services, not data: never sent to LangSmith
NOT_DATA = ("db", "embedder", "reranker", "llm")


def _data_only(inputs: dict) -> dict:
    return {key: value for key, value in inputs.items() if key not in NOT_DATA}


def traceable(
    name: str,
    *,
    run_type: str = "chain",
    process_outputs: Callable[[Any], dict] | None = None,
) -> Callable[[F], F]:
    """Mark a function as a step in the trace. Costs nothing while tracing is off."""
    return _traceable(  # type: ignore[return-value]
        name=name,
        run_type=run_type,
        process_inputs=_data_only,
        process_outputs=process_outputs,
    )
