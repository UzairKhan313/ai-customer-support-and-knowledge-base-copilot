import logging
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import DependencyError, PdfReadError

from app.services.parsers.base import ParsedPage, ParseError
from app.services.parsers.cleaning import clean_text, remove_repeated_lines

logger = logging.getLogger(__name__)

MAX_PAGES = 1000  # safety limit: a huge PDF shouldn't block the worker for hours


def parse_pdf(data: bytes) -> list[ParsedPage]:
    """Extract cleaned text from a PDF, page by page. Raises ParseError if impossible."""
    try:
        reader = PdfReader(BytesIO(data))
    except (PdfReadError, ValueError) as exc:
        raise ParseError("This PDF is damaged or can't be read") from exc

    if reader.is_encrypted:
        # Many "encrypted" PDFs only restrict printing and open with an empty password
        try:
            opened = reader.decrypt("")
        except (DependencyError, NotImplementedError) as exc:
            raise ParseError("This PDF uses encryption that isn't supported") from exc
        if not opened:
            raise ParseError("This PDF is password-protected")

    if len(reader.pages) > MAX_PAGES:
        raise ParseError(f"PDFs can have at most {MAX_PAGES} pages")

    raw_pages: list[str] = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            raw_pages.append(page.extract_text() or "")
        except Exception:  # one broken page shouldn't fail the whole document
            logger.warning("Could not extract text from PDF page %s", number)
            raw_pages.append("")

    raw_pages = remove_repeated_lines(raw_pages)
    pages = [
        ParsedPage(page_number=number, text=clean_text(text))
        for number, text in enumerate(raw_pages, start=1)
    ]
    pages = [page for page in pages if page.text]  # skip blank pages, keep real page numbers

    if not pages:
        raise ParseError(
            "No text found in this PDF. It may contain only scanned images "
            "(text recognition/OCR isn't supported yet)."
        )
    return pages
