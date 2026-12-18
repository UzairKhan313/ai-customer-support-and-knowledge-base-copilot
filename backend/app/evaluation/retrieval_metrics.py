"""
M54: did search find the right documents? Pure math, no LLM and no database, so every
number can be checked by hand (see tests/test_retrieval_metrics.py).

For ONE question we compare the documents search returned (best first) with the
documents that really contain the answer (`relevant_document_ids` in the dataset):

    retrieved: [Shipping, Return Policy, FAQ]      relevant: {Return Policy}

    hit        1     a relevant document was found at all
    precision  1/3   share of what was found that is relevant (less noise = higher)
    recall     1/1   share of the relevant documents that were found (nothing missed)
    reciprocal 1/2   1 / position of the FIRST relevant document (best first = 1)

Averaged over the dataset: hit rate, precision@k, recall@k and MRR (mean reciprocal rank).

Search returns CHUNKS; several chunks can come from one document. Documents are counted
once, at the position of their best chunk, so 5 chunks of the same document don't look
like 5 correct finds.
"""

from collections.abc import Collection, Hashable, Iterable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievalScores:
    """The scores of one question, each from 0 (bad) to 1 (perfect)."""

    hit: float
    precision: float
    recall: float
    reciprocal_rank: float
    first_relevant_rank: int | None  # 1 = the best result was relevant; None = not found


@dataclass(frozen=True)
class RetrievalSummary:
    """The averages over a dataset."""

    questions: int  # questions with at least one relevant document (the ones measured)
    hit_rate: float
    precision: float
    recall: float
    mrr: float


def unique_in_order[T: Hashable](items: Iterable[T]) -> list[T]:
    """Chunk → document ids, each document once, at the position of its best chunk."""
    return list(dict.fromkeys(items))


def score[T: Hashable](
    retrieved: Sequence[T], relevant: Collection[T], k: int | None = None
) -> RetrievalScores:
    """
    Compare the documents search found (best first) with the relevant ones.
    `k` keeps only the top k results (default: all that were returned).
    """
    if not relevant:
        raise ValueError("A question needs at least one relevant document to be scored")
    top = unique_in_order(retrieved)[:k] if k is not None else unique_in_order(retrieved)
    relevant_set = set(relevant)
    found = [item for item in top if item in relevant_set]
    first_rank = next(
        (rank for rank, item in enumerate(top, start=1) if item in relevant_set), None
    )
    return RetrievalScores(
        hit=1.0 if found else 0.0,
        # Of what was returned: how much is relevant. Nothing returned = nothing right.
        precision=len(found) / len(top) if top else 0.0,
        recall=len(found) / len(relevant_set),
        reciprocal_rank=1 / first_rank if first_rank else 0.0,
        first_relevant_rank=first_rank,
    )


def summarize(scores: Sequence[RetrievalScores]) -> RetrievalSummary:
    """Average every score over the questions (all zeros for an empty dataset)."""
    n = len(scores)

    def mean(values: Iterable[float]) -> float:
        return round(sum(values) / n, 4) if n else 0.0

    return RetrievalSummary(
        questions=n,
        hit_rate=mean(s.hit for s in scores),
        precision=mean(s.precision for s in scores),
        recall=mean(s.recall for s in scores),
        mrr=mean(s.reciprocal_rank for s in scores),
    )
