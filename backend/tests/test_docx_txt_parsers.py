import pytest

from app.models.document import DocumentSourceType
from app.services.parsers import ParseError, parse_document
from app.services.parsers.docx_parser import parse_docx
from app.services.parsers.txt_parser import decode_text, parse_txt
from tests.docx_factory import make_docx, zip_with_document_xml
from tests.pdf_factory import make_pdf

# ---------- DOCX ----------


def test_docx_is_split_into_sections_at_headings():
    docx = make_docx(
        [
            ("p", "Welcome to TechStore."),
            ("heading", "Return Policy"),
            ("p", "Items can be returned within 30 days."),
            ("p", "Bring your receipt."),
            ("heading", "Shipping"),
            ("p", "Orders ship in 2 days."),
        ]
    )

    pages = parse_docx(docx)

    assert [(page.page_number, page.heading) for page in pages] == [
        (1, None),
        (2, "Return Policy"),
        (3, "Shipping"),
    ]
    assert pages[1].text == (
        "Return Policy\nItems can be returned within 30 days.\nBring your receipt."
    )


def test_docx_tables_become_rows():
    docx = make_docx(
        [("heading", "Prices"), ("table", [["Plan", "Price"], ["Basic", "$10"], ["Pro", "$25"]])]
    )
    assert parse_docx(docx)[0].text == "Prices\nPlan | Price\nBasic | $10\nPro | $25"


def test_docx_special_characters_survive():
    docx = make_docx([("p", "Café & crème <brûlée> costs €5")])
    assert parse_docx(docx)[0].text == "Café & crème <brûlée> costs €5"


def test_empty_docx_raises():
    with pytest.raises(ParseError, match="No text"):
        parse_docx(make_docx([("p", "   ")]))


def test_damaged_docx_raises():
    with pytest.raises(ParseError, match="damaged"):
        parse_docx(b"PK\x03\x04 not really a zip")
    with pytest.raises(ParseError, match="damaged"):
        parse_docx(zip_with_document_xml(b"<not-closed"))


def test_malicious_xml_is_rejected():
    # "Billion laughs": a few lines of XML that expand to gigabytes in a naive parser
    bomb = (
        b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">'
        b'<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">]>'
        b"<lolz>&lol2;</lolz>"
    )
    with pytest.raises(ParseError):
        parse_docx(zip_with_document_xml(bomb))


# ---------- TXT ----------


def test_txt_utf8_with_bom():
    assert parse_txt("\ufeffHello wörld".encode())[0].text == "Hello wörld"


def test_txt_old_windows_encoding():
    assert decode_text("Café €5".encode("cp1252")) == "Café €5"


def test_empty_txt_raises():
    with pytest.raises(ParseError, match="empty"):
        parse_txt(b"  \n\n  ")


# ---------- Dispatcher ----------


def test_parse_document_picks_the_right_parser():
    assert parse_document(DocumentSourceType.TXT, b"Plain text")[0].text == "Plain text"
    assert parse_document(DocumentSourceType.PDF, make_pdf([["From PDF"]]))[0].text == "From PDF"
    docx = make_docx([("p", "From Word")])
    assert parse_document(DocumentSourceType.DOCX, docx)[0].text == "From Word"


def test_parse_document_rejects_urls():
    with pytest.raises(ParseError):
        parse_document(DocumentSourceType.URL, b"")
