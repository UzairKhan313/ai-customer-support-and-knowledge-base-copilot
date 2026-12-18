"""M54: the metric math, checked on small examples you can work out by hand."""

import pytest

from app.evaluation.retrieval_metrics import (
    RetrievalScores,
    score,
    summarize,
    unique_in_order,
)


def test_perfect_search():
    result = score(["returns"], {"returns"})

    assert result == RetrievalScores(
        hit=1.0, precision=1.0, recall=1.0, reciprocal_rank=1.0, first_relevant_rank=1
    )


def test_relevant_document_found_second():
    # Found 3 documents, the relevant one is 2nd
    result = score(["shipping", "returns", "faq"], {"returns"})

    assert result.hit == 1.0
    assert result.precision == pytest.approx(1 / 3)  # 1 of the 3 found is relevant
    assert result.recall == 1.0  # the only relevant document was found
    assert result.reciprocal_rank == 0.5  # 1 / position 2
    assert result.first_relevant_rank == 2


def test_two_relevant_documents_one_found():
    result = score(["returns", "faq"], {"returns", "warranty"})

    assert result.precision == 0.5  # returns ✓, faq ✗
    assert result.recall == 0.5  # returns found, warranty missed
    assert result.reciprocal_rank == 1.0


def test_nothing_relevant_found():
    result = score(["shipping", "faq"], {"returns"})

    assert result == RetrievalScores(
        hit=0.0, precision=0.0, recall=0.0, reciprocal_rank=0.0, first_relevant_rank=None
    )


def test_nothing_returned_at_all():
    assert score([], {"returns"}).precision == 0.0


def test_chunks_of_one_document_count_once():
    # 3 chunks of "returns" then 1 of "faq": two documents, not four results
    result = score(["returns", "returns", "faq", "returns"], {"returns"})

    assert result.precision == 0.5
    assert unique_in_order(["b", "a", "b", "c", "a"]) == ["b", "a", "c"]


def test_only_the_top_k_count():
    retrieved = ["shipping", "faq", "returns"]

    assert score(retrieved, {"returns"}, k=2).hit == 0.0  # 3rd place is outside the top 2
    assert score(retrieved, {"returns"}, k=3).reciprocal_rank == pytest.approx(1 / 3)


def test_a_question_needs_relevant_documents():
    with pytest.raises(ValueError):
        score(["returns"], set())


def test_summary_averages_the_questions():
    scores = [
        score(["returns"], {"returns"}),  # hit, P 1, R 1, RR 1
        score(["shipping", "returns"], {"returns"}),  # hit, P 0.5, R 1, RR 0.5
        score(["faq"], {"warranty"}),  # miss: all 0
        score(["faq", "returns"], {"returns", "warranty"}),  # hit, P 0.5, R 0.5, RR 0.5
    ]

    summary = summarize(scores)

    assert summary.questions == 4
    assert summary.hit_rate == 0.75  # 3 of 4
    assert summary.precision == 0.5  # (1 + 0.5 + 0 + 0.5) / 4
    assert summary.recall == 0.625  # (1 + 1 + 0 + 0.5) / 4
    assert summary.mrr == 0.5  # (1 + 0.5 + 0 + 0.5) / 4


def test_summary_of_nothing():
    summary = summarize([])

    assert summary.questions == 0 and summary.mrr == 0.0
