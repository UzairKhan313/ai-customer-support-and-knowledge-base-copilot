"""M55: the RAGAS-style metrics, with a fake judge whose replies we choose."""

import asyncio
import json

import pytest

from app.evaluation import ragas_metrics as m
from app.services.llm import LLMResponse


class FakeJudge:
    """Replies with the given text; remembers the prompts it got."""

    providers = ["fake"]

    def __init__(self, reply) -> None:
        self.reply = reply if isinstance(reply, str) else json.dumps(reply)
        self.prompts: list[list[dict]] = []

    async def complete(self, messages, **options) -> LLMResponse:
        self.prompts.append(messages)
        return LLMResponse(self.reply, "fake", "judge", 10, 10, 5)


class FakeEmbedder:
    """Same text → same vector; questions about returns point the same way."""

    async def aembed_documents(self, texts):
        return [[1.0, 0.0] if "return" in text.lower() else [0.0, 1.0] for text in texts]


def run(coroutine):
    return asyncio.run(coroutine)


# ---------- reading the judge's JSON ----------


@pytest.mark.parametrize(
    "text",
    [
        '{"claims": []}',
        '```json\n{"claims": []}\n```',
        'Here you go: {"claims": []} Hope it helps.',
    ],
)
def test_json_is_found_even_when_wrapped(text):
    assert m.parse_json(text) == {"claims": []}


def test_not_json_is_an_error():
    with pytest.raises(m.JudgeError):
        m.parse_json("I think the answer is fine.")


# ---------- faithfulness ----------


def test_faithfulness_is_the_share_of_supported_claims():
    judge = FakeJudge(
        {
            "claims": [
                {"claim": "Returns within 30 days", "supported": True},
                {"claim": "Refund in 5 days", "supported": True},
                {"claim": "Free return shipping", "supported": False},  # made up
            ]
        }
    )

    result = run(m.faithfulness(judge, "answer", ["source one", "source two"]))

    assert result.score == pytest.approx(2 / 3)
    assert len(result.details) == 3
    assert "[1] source one" in judge.prompts[0][1]["content"]  # numbered sources


def test_an_answer_without_claims_cant_be_scored():
    assert run(m.faithfulness(FakeJudge({"claims": []}), "I don't know.", ["s"])).score is None


# ---------- answer relevancy ----------


def test_relevant_answer_scores_high():
    judge = FakeJudge(
        {"questions": ["Can I return it?", "What is the return window?"], "noncommittal": False}
    )

    result = run(m.answer_relevancy(judge, FakeEmbedder(), "How do returns work?", "answer"))

    assert result.score == pytest.approx(1.0)  # both generated questions match


def test_off_topic_answer_scores_low():
    judge = FakeJudge({"questions": ["How fast is shipping?"], "noncommittal": False})

    result = run(m.answer_relevancy(judge, FakeEmbedder(), "How do returns work?", "answer"))

    assert result.score == pytest.approx(0.0)


def test_evasive_answer_scores_zero():
    judge = FakeJudge({"questions": ["Can I return it?"], "noncommittal": True})

    result = run(m.answer_relevancy(judge, FakeEmbedder(), "Returns?", "I don't know."))

    assert result.score == 0.0 and result.details["noncommittal"] is True


# ---------- context precision ----------


@pytest.mark.parametrize(
    ("useful", "expected"),
    [
        ([True, False, True], (1 / 1 + 2 / 3) / 2),  # useful at 1 and 3
        ([False, True], 1 / 2),  # the useful source only 2nd
        ([True, True], 1.0),
        ([False, False], 0.0),
        ([], None),
    ],
)
def test_average_precision(useful, expected):
    assert m.average_precision(useful) == (None if expected is None else pytest.approx(expected))


def test_context_precision_reads_one_verdict_per_source():
    judge = FakeJudge({"sources": [{"source": 2, "useful": True}]})  # source 1 left out

    result = run(m.context_precision(judge, "Q?", "A", ["one", "two"]))

    assert result.details == [False, True]
    assert result.score == 0.5


# ---------- context recall ----------


def test_context_recall_is_the_share_of_the_correct_answer_in_the_sources():
    judge = FakeJudge(
        {
            "statements": [
                {"statement": "30 days", "in_sources": True},
                {"statement": "Unused only", "in_sources": False},
            ]
        }
    )

    assert run(m.context_recall(judge, "30 days, unused only", ["30 days"])).score == 0.5


def test_no_sources_means_nothing_recalled():
    judge = FakeJudge("never called")

    assert run(m.context_recall(judge, "30 days", [])).score == 0.0
    assert judge.prompts == []  # no LLM call needed


def test_a_wrong_shape_is_an_error():
    with pytest.raises(m.JudgeError):
        run(m.context_recall(FakeJudge({"statements": "lots"}), "A", ["s"]))
