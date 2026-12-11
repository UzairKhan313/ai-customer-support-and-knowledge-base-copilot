from collections.abc import Callable

from app.models.document import DocumentSourceType
from app.services.parsers.base import ParsedPage, ParseError
from app.services.parsers.docx_parser import parse_docx
from app.services.parsers.pdf_parser import parse_pdf
from app.services.parsers.txt_parser import parse_txt

__all__ = ["ParsedPage", "ParseError", "parse_document"]

_PARSERS: dict[DocumentSourceType, Callable[[bytes], list[ParsedPage]]] = {
    DocumentSourceType.PDF: parse_pdf,
    DocumentSourceType.DOCX: parse_docx,
    DocumentSourceType.TXT: parse_txt,
}


def parse_document(source_type: DocumentSourceType, data: bytes) -> list[ParsedPage]:
    """Single entry point: pick the right parser for a file type (used by the worker, M29)."""
    parser = _PARSERS.get(source_type)
    if parser is None:
        raise ParseError(f"Files of type '{source_type}' can't be parsed")
    return parser(data)
