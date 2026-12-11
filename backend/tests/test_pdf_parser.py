import pytest

from app.services.parsers.base import ParseError
from app.services.parsers.cleaning import (
    clean_text,
    fix_hyphenation,
    normalize_whitespace,
    remove_repeated_lines,
    unwrap_lines,
)
from app.services.parsers.pdf_parser import parse_pdf
from tests.pdf_factory import make_pdf

# ---------- Cleaning (pure functions) ----------


def test_normalize_whitespace():
    raw = "  Hello\t\u00a0world  \r\n\r\n\r\n\r\nNext   paragraph  "
    assert normalize_whitespace(raw) == "Hello world\n\nNext paragraph"


def test_fix_hyphenation_joins_broken_words():
    assert fix_hyphenation("infor-\nmation") == "information"
    assert fix_hyphenation("COVID-\n19") == "COVID-\n19"  # not lowercase → left alone


def test_unwrap_lines_joins_sentences_but_keeps_structure():
    text = "You can return items\nwithin 30 days.\nRefunds:\n- take 5 days\n- go to your card"
    assert unwrap_lines(text) == (
        "You can return items within 30 days.\nRefunds:\n- take 5 days\n- go to your card"
    )


def test_clean_text_pipeline():
    raw = "The re-\nturn  window is\nthirty days."
    assert clean_text(raw) == "The return window is thirty days."


def test_remove_repeated_headers_and_footers():
    pages = [f"ACME Corp\nSection {i} text.\nPage {i} of 4" for i in range(1, 5)]
    assert remove_repeated_lines(pages) == [f"Section {i} text." for i in range(1, 5)]


def test_short_documents_are_left_alone():
    pages = ["Header\nA", "Header\nB"]  # 2 pages: can't tell a header from real text
    assert remove_repeated_lines(pages) == pages


# ---------- parse_pdf (real PDFs built in memory) ----------


def test_parse_pdf_keeps_page_numbers():
    pdf = make_pdf([["Return Policy", "Returns within 30 days."], ["Shipping takes 3 days."]])

    pages = parse_pdf(pdf)

    assert [page.page_number for page in pages] == [1, 2]
    assert pages[0].text == "Return Policy\nReturns within 30 days."
    assert pages[1].text == "Shipping takes 3 days."


def test_parse_pdf_skips_blank_pages_but_keeps_real_numbers():
    pages = parse_pdf(make_pdf([["Hello"], [], ["World"]]))
    assert [(page.page_number, page.text) for page in pages] == [(1, "Hello"), (3, "World")]


def test_parse_pdf_removes_headers_and_footers():
    pdf = make_pdf([["ACME Corp", f"Section {i} intro.", f"Page {i} of 3"] for i in range(1, 4)])
    assert [page.text for page in parse_pdf(pdf)] == [f"Section {i} intro." for i in range(1, 4)]


def test_pdf_without_text_raises():
    with pytest.raises(ParseError, match="No text found"):
        parse_pdf(make_pdf([[]]))


def test_damaged_pdf_raises():
    with pytest.raises(ParseError, match="damaged"):
        parse_pdf(b"%PDF-1.4 this is not really a pdf")
