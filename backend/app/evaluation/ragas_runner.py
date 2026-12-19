"""
M55: run a dataset through the assistant and grade every answer (in the worker).

For each question: answer it exactly like the chat does (same search + prompt), then ask
the judge LLM for the four RAGAS-style scores, and add the M54 search scores. Progress is
saved after every question, so the page can show it and a crash keeps what was done.

About 5 LLM calls per question: questions are handled one at a time with a pause between
them, to stay inside the free tiers' requests-per-minute limits.
"""

import asyncio
import logging
import uuid
from collections.abc import Awaitable
from datetime import UTC, datetime
from statistics import fmean

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.evaluation import ragas_metrics
from app.evaluation.ragas_metrics import MetricResult
from app.evaluation.retrieval_eval import search_config
from app.evaluation.retrieval_metrics import score
from app.models.evaluation import EvalQuestion, EvalResult, EvalRun, EvalRunStatus
from app.rag.answer import answer_question
from app.services.embeddings import EmbeddingService, get_embedding_service
from app.services.llm import LLMService, get_llm_service

logger = logging.getLogger(__name__)

METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")
# summary name → the per-question retrieval score it averages (M54)
RETRIEVAL_METRICS = {
    "hit_rate": "hit",
    "retrieval_precision": "precision",
    "retrieval_recall": "recall",
    "mrr": "reciprocal_rank",
}


async def _measure(name: str, compute: Awaitable[MetricResult], errors: list[str]):
    """One metric. A failed judge call costs only that score, not the whole question."""
    try:
        return await compute
    except Exception as error:  # noqa: BLE001 — any judge/LLM failure is recorded, not raised
        logger.warning("Metric %s failed: %s", name, error)
        errors.append(f"{name}: {error}")
        return MetricResult(None, None)


async def evaluate_question(
    db: AsyncSession,
    run: EvalRun,
    question: EvalQuestion,
    position: int,
    *,
    llm: LLMService,
    embedder: EmbeddingService,
) -> EvalResult:
    config = search_config(**run.settings)
    result = EvalResult(
        run_id=run.id,
        question_id=question.id,
        position=position,
        question=question.question,
        expected_answer=question.expected_answer,
        sources=[],
        judgements={},
    )
    try:
        answer = await answer_question(
            db, run.organization_id, question.question, config=config, llm=llm, embedder=embedder
        )
    except Exception as error:  # noqa: BLE001 — the answer itself failed (e.g. all LLMs down)
        result.error = f"answer: {error}"
        return result

    chunks = answer.retrieval.chunks if answer.retrieval else []
    contexts = [chunk.content for chunk in chunks]
    result.answer = answer.answer
    result.latency_ms = answer.latency_ms
    result.sources = [{"title": chunk.document_title, "text": chunk.content} for chunk in chunks]

    # One judge call at a time (not asyncio.gather): parallel calls hit rate limits
    errors: list[str] = []
    metrics = {
        "faithfulness": ragas_metrics.faithfulness(llm, answer.answer, contexts),
        "answer_relevancy": ragas_metrics.answer_relevancy(
            llm, embedder, question.question, answer.answer
        ),
        "context_precision": ragas_metrics.context_precision(
            llm, question.question, question.expected_answer, contexts
        ),
        "context_recall": ragas_metrics.context_recall(llm, question.expected_answer, contexts),
    }
    for name, compute in metrics.items():
        metric = await _measure(name, compute, errors)
        setattr(result, name, None if metric.score is None else round(metric.score, 4))
        result.judgements[name] = metric.details

    if question.relevant_document_ids:  # M54: did search find the right documents?
        found = list(dict.fromkeys(chunk.document_id for chunk in chunks))
        retrieval = score(found, question.relevant_document_ids, k=config.top_k)
        result.retrieval = {
            "hit": retrieval.hit,
            "precision": round(retrieval.precision, 4),
            "recall": round(retrieval.recall, 4),
            "reciprocal_rank": round(retrieval.reciprocal_rank, 4),
        }
    result.error = "; ".join(errors) or None
    return result


def summarize(results: list[EvalResult]) -> dict[str, float | int | None]:
    """Averages over the questions where each score could be measured (None = never)."""
    summary: dict[str, float | int | None] = {}
    for name in METRICS:
        values = [getattr(r, name) for r in results if getattr(r, name) is not None]
        summary[name] = round(fmean(values), 4) if values else None
    for name, key in RETRIEVAL_METRICS.items():
        values = [r.retrieval[key] for r in results if r.retrieval]
        summary[name] = round(fmean(values), 4) if values else None
    summary["failed_questions"] = sum(1 for r in results if r.answer is None)
    latencies = [r.latency_ms for r in results if r.latency_ms is not None]
    summary["avg_answer_ms"] = round(fmean(latencies)) if latencies else None
    return summary


async def run_evaluation(
    db: AsyncSession,
    run_id: uuid.UUID,
    *,
    llm: LLMService | None = None,
    embedder: EmbeddingService | None = None,
    pause_seconds: float | None = None,
) -> EvalRunStatus | None:
    run = await db.get(EvalRun, run_id)
    if run is None:  # deleted before the worker got to it
        return None
    llm = llm or get_llm_service()
    embedder = embedder or get_embedding_service()
    pause = settings.eval_pause_seconds if pause_seconds is None else pause_seconds

    questions = list(
        await db.scalars(
            select(EvalQuestion)
            .where(EvalQuestion.dataset_id == run.dataset_id)
            .order_by(EvalQuestion.created_at, EvalQuestion.id)
            .limit(run.question_count)
        )
    )
    run.status = EvalRunStatus.RUNNING
    run.started_at = datetime.now(UTC)
    await db.commit()

    results: list[EvalResult] = []
    try:
        if not llm.providers:
            raise RuntimeError("No LLM provider configured: set GROQ_API_KEY or GEMINI_API_KEY")
        for position, question in enumerate(questions):
            if position and pause:
                await asyncio.sleep(pause)
            result = await evaluate_question(
                db, run, question, position, llm=llm, embedder=embedder
            )
            db.add(result)
            results.append(result)
            run.completed_count = position + 1
            await db.commit()  # progress is visible, and kept if the worker stops
        if results and all(result.answer is None for result in results):
            raise RuntimeError(results[0].error or "No question could be answered")
    except Exception as error:  # noqa: BLE001 — the run is marked failed with the reason
        logger.exception("Evaluation run %s failed", run_id)
        await db.rollback()
        run = await db.get(EvalRun, run_id)
        if run is None:
            return None
        run.status = EvalRunStatus.FAILED
        run.error = str(error)[:1000]
    else:
        run.status = EvalRunStatus.COMPLETED
        run.summary = summarize(results)
    run.finished_at = datetime.now(UTC)
    await db.commit()
    return run.status


async def run_experiment(
    session_factory, experiment_id: uuid.UUID, *, pause_seconds: float | None = None, **options
) -> list[EvalRunStatus | None]:
    """
    M56: an experiment's runs, ONE AFTER ANOTHER (never in parallel: free-tier limits).
    Each run gets its own database session, like separate jobs.
    """
    async with session_factory() as db:
        run_ids = list(
            await db.scalars(
                select(EvalRun.id)
                .where(
                    EvalRun.experiment_id == experiment_id,
                    EvalRun.status == EvalRunStatus.QUEUED,
                )
                .order_by(EvalRun.created_at, EvalRun.id)
            )
        )
    pause = settings.eval_pause_seconds if pause_seconds is None else pause_seconds
    statuses = []
    for index, run_id in enumerate(run_ids):
        if index and pause:
            await asyncio.sleep(pause)
        async with session_factory() as db:
            statuses.append(
                await run_evaluation(db, run_id, pause_seconds=pause_seconds, **options)
            )
    return statuses
