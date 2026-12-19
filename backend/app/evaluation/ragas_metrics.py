"""
M55: answer-quality metrics, implemented from the definitions of the RAGAS paper
(Es et al., "RAGAS: Automated Evaluation of Retrieval Augmented Generation", 2023).
An LLM acts as the judge; each metric is ONE judge call (free-tier limits), returning
JSON that we turn into a score from 0 (bad) to 1 (good).

    faithfulness       Is every claim in the answer supported by the sources?
                       claims supported / claims made. Catches made-up facts.
    answer_relevancy   Does the answer address the question? The judge writes the
                       questions the answer would fit; their similarity to the real
                       question (embeddings). An evasive answer scores 0.
    context_precision  Were the useful sources ranked first? Average precision over the
                       sources, each judged useful or not for the correct answer.
    context_recall     Did the sources contain the correct answer? Statements of the
                       correct answer found in the sources / all its statements.

A score is None when it can't be measured (e.g. "I don't know" makes no claims).
"""

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

from app.services.embeddings import EmbeddingService
from app.services.llm import LLMService

JUDGE_MAX_TOKENS = 1500
SOURCE_CHARS = 1500  # per source in a judge prompt: keeps prompts small on free tiers


class JudgeError(Exception):
    """The judge's reply wasn't the JSON we asked for."""


@dataclass(frozen=True)
class MetricResult:
    score: float | None
    details: Any = field(default=None)  # what the judge decided, shown in the UI


def parse_json(text: str) -> Any:
    """The judge's JSON, even when wrapped in ```json fences or a sentence."""
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"(\{.*\}|\[.*\])", cleaned, flags=re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass
    raise JudgeError(f"The judge didn't answer in JSON: {text[:200]!r}")


def _sources(contexts: list[str]) -> str:
    return "\n\n".join(
        f"[{number}] {context[:SOURCE_CHARS]}" for number, context in enumerate(contexts, 1)
    )


async def _judge(llm: LLMService, instructions: str, content: str) -> Any:
    response = await llm.complete(
        [
            {
                "role": "system",
                "content": "You are a strict evaluator of a support assistant. "
                + instructions
                + " Reply with JSON only, no other text.",
            },
            {"role": "user", "content": content},
        ],
        temperature=0.0,
        max_tokens=JUDGE_MAX_TOKENS,
    )
    return parse_json(response.text)


def _items(data: Any, key: str) -> list[dict]:
    items = data.get(key) if isinstance(data, dict) else data
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise JudgeError(f"Expected a list under {key!r}")
    return items


# ---------- faithfulness ----------


async def faithfulness(llm: LLMService, answer: str, contexts: list[str]) -> MetricResult:
    data = await _judge(
        llm,
        "Split the ANSWER into its factual claims (skip greetings and source markers like "
        "[1]). For each claim decide if the SOURCES support it. Format: "
        '{"claims": [{"claim": "...", "supported": true}]}',
        f"SOURCES:\n{_sources(contexts)}\n\nANSWER:\n{answer}",
    )
    claims = _items(data, "claims")
    if not claims:
        return MetricResult(None, [])  # nothing claimed: nothing to check
    supported = sum(1 for claim in claims if claim.get("supported") is True)
    return MetricResult(supported / len(claims), claims)


# ---------- answer relevancy ----------


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


async def answer_relevancy(
    llm: LLMService, embedder: EmbeddingService, question: str, answer: str
) -> MetricResult:
    data = await _judge(
        llm,
        "Write 3 different questions that the ANSWER would be a good reply to. Also say if "
        "the answer is noncommittal: evasive, vague or 'I don't know'. Format: "
        '{"questions": ["...", "...", "..."], "noncommittal": false}',
        f"ANSWER:\n{answer}",
    )
    if not isinstance(data, dict):
        raise JudgeError("Expected an object")
    generated = [q for q in data.get("questions", []) if isinstance(q, str) and q.strip()]
    details = {"questions": generated, "noncommittal": data.get("noncommittal") is True}
    if details["noncommittal"]:
        return MetricResult(0.0, details)  # RAGAS: an evasive answer isn't relevant
    if not generated:
        raise JudgeError("No questions generated")
    vectors = await embedder.aembed_documents([question, *generated])
    similarities = [cosine(vectors[0], vector) for vector in vectors[1:]]
    return MetricResult(max(0.0, sum(similarities) / len(similarities)), details)


# ---------- context precision ----------


def average_precision(useful: list[bool]) -> float | None:
    """Useful sources ranked first score higher: mean of precision@k at each useful source."""
    if not any(useful):
        return 0.0 if useful else None
    total, found = 0.0, 0
    for k, is_useful in enumerate(useful, start=1):
        if is_useful:
            found += 1
            total += found / k
    return total / found


async def context_precision(
    llm: LLMService, question: str, reference: str, contexts: list[str]
) -> MetricResult:
    if not contexts:
        return MetricResult(None, [])
    data = await _judge(
        llm,
        "For each numbered SOURCE, decide if it was useful to arrive at the CORRECT ANSWER "
        'to the QUESTION. Format: {"sources": [{"source": 1, "useful": true}]} with one '
        "entry per source, in order.",
        f"QUESTION:\n{question}\n\nCORRECT ANSWER:\n{reference}\n\nSOURCES:\n{_sources(contexts)}",
    )
    verdicts = {item.get("source"): item.get("useful") is True for item in _items(data, "sources")}
    useful = [verdicts.get(number, False) for number in range(1, len(contexts) + 1)]
    return MetricResult(average_precision(useful), useful)


# ---------- context recall ----------


async def context_recall(llm: LLMService, reference: str, contexts: list[str]) -> MetricResult:
    if not contexts:
        return MetricResult(0.0, [])  # nothing was found: nothing of the answer is covered
    data = await _judge(
        llm,
        "Split the CORRECT ANSWER into its statements. For each, decide if it can be found "
        'in (or inferred from) the SOURCES. Format: {"statements": [{"statement": "...", '
        '"in_sources": true}]}',
        f"CORRECT ANSWER:\n{reference}\n\nSOURCES:\n{_sources(contexts)}",
    )
    statements = _items(data, "statements")
    if not statements:
        raise JudgeError("No statements found in the correct answer")
    covered = sum(1 for statement in statements if statement.get("in_sources") is True)
    return MetricResult(covered / len(statements), statements)
