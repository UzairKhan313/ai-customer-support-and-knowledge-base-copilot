import pytest

from app.services.chunking import chunk_pages, estimate_tokens, split_text
from app.services.parsers.base import ParsedPage

SENTENCE = "Items can be returned within thirty days of delivery. "  # 54 characters


def test_short_text_is_one_chunk():
    assert split_text("Short policy text.", chunk_size=100, chunk_overlap=10) == [
        "Short policy text."
    ]


def test_chunks_never_exceed_the_size():
    text = SENTENCE * 40  # ~2,160 characters
    chunks = split_text(text, chunk_size=300, chunk_overlap=50)
    assert len(chunks) > 1
    assert all(len(chunk) <= 300 for chunk in chunks)


def test_paragraph_boundaries_are_preferred():
    first = "Returns. " + "We accept returns of unused items. " * 4
    second = "Shipping. " + "Orders ship within two business days. " * 4
    chunks = split_text(f"{first.strip()}\n\n{second.strip()}", chunk_size=200, chunk_overlap=0)
    assert chunks == [first.strip(), second.strip()]  # split exactly between the paragraphs


def test_long_paragraph_is_split_at_sentences():
    chunks = split_text(SENTENCE * 10, chunk_size=120, chunk_overlap=0)
    assert all(chunk.endswith("delivery.") for chunk in chunks)  # never cut mid-sentence


def test_neighbouring_chunks_overlap():
    sentences = [f"Sentence number {i} explains a rule. " for i in range(30)]
    chunks = split_text("".join(sentences), chunk_size=200, chunk_overlap=80)
    for previous, current in zip(chunks, chunks[1:], strict=False):
        last_sentence_of_previous = previous.split(". ")[-1]
        assert last_sentence_of_previous in current  # the boundary sentence appears in both


def test_unbroken_text_is_cut_hard():
    chunks = split_text("x" * 250, chunk_size=100, chunk_overlap=0)
    assert [len(chunk) for chunk in chunks] == [100, 100, 50]


def test_no_words_are_lost():
    text = " ".join(f"word{i}" for i in range(500))
    chunks = split_text(text, chunk_size=150, chunk_overlap=30)
    assert set(text.split()) <= set(" ".join(chunks).split())


def test_invalid_settings_raise():
    with pytest.raises(ValueError):
        split_text("text", chunk_size=100, chunk_overlap=100)
    with pytest.raises(ValueError):
        split_text("text", chunk_size=0, chunk_overlap=0)


def test_chunk_pages_keeps_page_numbers_headings_and_global_index():
    pages = [
        ParsedPage(page_number=1, text=SENTENCE * 6, heading="Return Policy"),
        ParsedPage(page_number=3, text="Shipping is free.", heading="Shipping"),
        ParsedPage(page_number=4, text="- * -"),  # punctuation only: skipped
    ]

    chunks = chunk_pages(pages, chunk_size=150, chunk_overlap=20)

    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert {chunk.page_number for chunk in chunks} == {1, 3}  # never mixes pages
    assert all(c.heading == "Return Policy" for c in chunks if c.page_number == 1)
    assert chunks[-1].text == "Shipping is free."
    assert chunks[-1].heading == "Shipping"


def test_estimate_tokens():
    assert estimate_tokens("a" * 1000) == 250
