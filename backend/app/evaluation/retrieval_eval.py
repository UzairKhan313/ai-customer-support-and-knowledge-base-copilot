"""
M54: run every question of a dataset through search (no LLM) and score the results.

The questions are searched exactly like a chat question, through the same pipeline (M41),
so the numbers describe what the assistant really gets as sources. Query rewriting is
off: it only changes follow-up questions, and dataset questions stand on their own.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.evaluation.retrieval_metrics import RetrievalScores, RetrievalSummary, score, summarize
from app.models.evaluation import EvalQuestion
from app.retrieval.pipeline import PipelineConfig, retrieve
from app.retrieval.reranker import RerankerService, get_reranker_service
from app.services.embeddings import EmbeddingService


@dataclass(frozen=True)
class FoundDocument:
    document_id: uuid.UUID
    title: str


@dataclass(frozen=True)
class QuestionResult:
    question: EvalQuestion
    found: list[FoundDocument]  # best first, each document once
    scores: RetrievalScores


@dataclass(frozen=True)
class RetrievalEvaluation:
    config: PipelineConfig
    summary: RetrievalSummary
    results: list[QuestionResult]
    skipped: int  # questions without relevant documents: nothing to compare with


def search_config(*, use_keyword: bool, use_rerank: bool, top_k: int) -> PipelineConfig:
    return PipelineConfig.from_settings(
        use_rewrite=False, use_keyword=use_keyword, use_rerank=use_rerank, top_k=top_k
    )


async def evaluate_retrieval(
    db: AsyncSession,
    organization_id: uuid.UUID,
    questions: Sequence[EvalQuestion],
    config: PipelineConfig,
    *,
    embedder: EmbeddingService | None = None,
    reranker: RerankerService | None = None,
) -> RetrievalEvaluation:
    scorable = [q for q in questions if q.relevant_document_ids]
    if config.use_rerank and reranker is None:
        reranker = get_reranker_service()  # loaded once, not once per question
    results: list[QuestionResult] = []
    for question in scorable:
        retrieval = await retrieve(
            db,
            organization_id,
            question.question,
            config=config,
            embedder=embedder,
            reranker=reranker,
        )
        found: dict[uuid.UUID, FoundDocument] = {}
        for chunk in retrieval.chunks:  # best first: a document keeps its best position
            found.setdefault(
                chunk.document_id, FoundDocument(chunk.document_id, chunk.document_title)
            )
        scores = score(list(found), question.relevant_document_ids, k=config.top_k)
        results.append(QuestionResult(question, list(found.values()), scores))
    return RetrievalEvaluation(
        config=config,
        summary=summarize([result.scores for result in results]),
        results=results,
        skipped=len(questions) - len(scorable),
    )
