import pytest

from app.models.document import DocumentSourceType
from app.services.document_service import (
    FileTooLargeError,
    InvalidFileError,
    UnsupportedFileError,
    default_title,
    validate_upload,
)

PDF_BYTES = b"%PDF-1.4\n%%EOF"
DOCX_BYTES = b"PK\x03\x04rest-of-zip"


def test_valid_pdf():
    assert validate_upload("Policy.PDF", PDF_BYTES) == (DocumentSourceType.PDF, "application/pdf")


def test_valid_docx_and_txt():
    assert validate_upload("faq.docx", DOCX_BYTES)[0] is DocumentSourceType.DOCX
    assert validate_upload("notes.txt", "Héllo wörld".encode())[0] is DocumentSourceType.TXT


def test_unsupported_extension():
    with pytest.raises(UnsupportedFileError):
        validate_upload("virus.exe", b"MZ...")


def test_renamed_file_is_rejected():
    # An .exe renamed to .pdf: the name says PDF, the bytes don't
    with pytest.raises(InvalidFileError):
        validate_upload("policy.pdf", b"MZ\x90\x00 not a pdf")


def test_binary_disguised_as_txt_is_rejected():
    with pytest.raises(InvalidFileError):
        validate_upload("notes.txt", b"\x00\x01\x02binary")


def test_empty_and_too_large(monkeypatch):
    with pytest.raises(InvalidFileError):
        validate_upload("empty.txt", b"")
    with pytest.raises(FileTooLargeError):
        validate_upload("big.txt", b"a" * (10 * 1024 * 1024 + 1))


def test_default_title():
    assert default_title("C:\\docs\\Return Policy.pdf") == "Return Policy"
    assert default_title(".pdf") == "Untitled document"
