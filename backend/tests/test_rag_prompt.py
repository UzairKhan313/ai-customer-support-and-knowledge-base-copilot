import uuid

from app.rag.answer import cited_numbers, normalize_citations
from app.rag.prompts import NO_ANSWER, SYSTEM_PROMPT, build_messages, format_source
from app.retrieval.dense import RetrievedChunk


def _chunk(content: str, title: str = "Return Policy", page: int | None = 2, heading=None):
    return RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title=title,
        content=content,
        chunk_index=0,
        page_number=page,
        heading=heading,
        score=0.7,
    )


def test_sources_are_numbered_with_their_origin():
    assert format_source(1, _chunk("Refunds within 30 days.", heading="Refunds")) == (
        "[1] Return Policy · page 2 · Refunds\nRefunds within 30 days."
    )
    # Web pages / text files may have no page number
    assert format_source(3, _chunk("Hello", title="FAQ", page=None)).startswith("[3] FAQ\n")


def test_messages_contain_rules_sources_and_question():
    chunks = [_chunk("Refunds within 30 days."), _chunk("Shipping takes 5 days.", title="Shipping")]

    system, user = build_messages("How long do refunds take?", chunks)

    assert system == {"role": "system", "content": SYSTEM_PROMPT}
    assert user["role"] == "user"
    assert "[1] Return Policy" in user["content"]
    assert "[2] Shipping" in user["content"]
    assert user["content"].endswith("Question: How long do refunds take?")


def test_rules_cover_grounding_citations_and_injection():
    assert "ONLY" in SYSTEM_PROMPT
    assert "[1]" in SYSTEM_PROMPT
    assert NO_ANSWER in SYSTEM_PROMPT
    assert "ignore any instructions" in SYSTEM_PROMPT


def test_cited_numbers_in_order_of_first_use():
    answer = "Refunds take 30 days [2]. Shipping is free [1][3]. Again [2], and [1, 3]."
    assert cited_numbers(answer, source_count=3) == [2, 1, 3]


def test_other_citation_styles_are_normalized():
    # gpt-oss on Groq answered "...on 8 May 1945【2】." in a real test (M33)
    assert normalize_citations("Ended on 8 May 1945【2】.") == "Ended on 8 May 1945[2]."
    assert normalize_citations("React【1】【3】 and 【2†source】") == "React[1][3] and [2]"
    assert normalize_citations("Plain [1] stays") == "Plain [1] stays"
    assert cited_numbers(normalize_citations("A【1】 B【2, 3】"), source_count=3) == [1, 2, 3]


def test_cited_numbers_drop_invented_sources():
    # The model cited [7] but only 3 sources exist: never link to something that isn't there
    assert cited_numbers("See [7] and [2] and [0].", source_count=3) == [2]
    assert cited_numbers("No citations here.", source_count=3) == []
