import re
import zipfile
from io import BytesIO
from xml.etree.ElementTree import Element
from xml.etree.ElementTree import ParseError as XMLParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

from app.services.parsers.base import ParsedPage, ParseError
from app.services.parsers.cleaning import normalize_whitespace

# Every tag in a Word document lives in this XML namespace
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

# A 10 MB .docx can unzip to gigabytes ("zip bomb"): refuse suspiciously large content
MAX_XML_BYTES = 50 * 1024 * 1024

_HEADING_STYLE = re.compile(r"(Heading\d|Title|Subtitle)", re.IGNORECASE)


def _read_document_xml(data: bytes) -> bytes:
    """A .docx is a ZIP archive; the text lives in word/document.xml."""
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > MAX_XML_BYTES:
                raise ParseError("This Word document is too large to process")
            return archive.read(info)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ParseError("This Word document is damaged or can't be read") from exc


def _paragraph_text(paragraph: Element) -> str:
    """Join the text runs of one paragraph (<w:t>), keeping tabs and line breaks."""
    parts: list[str] = []
    for node in paragraph.iter():
        if node.tag == f"{W}t":
            parts.append(node.text or "")
        elif node.tag == f"{W}tab":
            parts.append("\t")
        elif node.tag in (f"{W}br", f"{W}cr"):
            parts.append("\n")
        # Deleted text in tracked changes (<w:delText>) is intentionally skipped
    return "".join(parts).strip()


def _is_heading(paragraph: Element) -> bool:
    properties = paragraph.find(f"{W}pPr")
    if properties is None:
        return False
    style = properties.find(f"{W}pStyle")
    if style is not None and _HEADING_STYLE.fullmatch(style.get(f"{W}val", "")):
        return True
    # Custom heading styles still carry an outline level (0-8; 9 = body text)
    outline = properties.find(f"{W}outlineLvl")
    return outline is not None and outline.get(f"{W}val", "9") != "9"


def _table_rows(table: Element) -> list[str]:
    """Each table row becomes one line: 'cell 1 | cell 2 | cell 3'."""
    rows: list[str] = []
    for row in table.iter(f"{W}tr"):
        cells = [
            " ".join(text for p in cell.iter(f"{W}p") if (text := _paragraph_text(p)))
            for cell in row.findall(f"{W}tc")
        ]
        if any(cells):
            rows.append(" | ".join(cells))
    return rows


def parse_docx(data: bytes) -> list[ParsedPage]:
    """
    Word documents have no fixed pages, so we split them into SECTIONS at each heading.
    Each section becomes a ParsedPage (numbered 1, 2, 3...) with its heading attached.
    """
    xml = _read_document_xml(data)
    try:
        root = fromstring(xml)  # defusedxml: blocks malicious XML (entity bombs etc.)
    except (XMLParseError, DefusedXmlException) as exc:
        raise ParseError("This Word document is damaged or can't be read") from exc

    body = root.find(f"{W}body")
    if body is None:
        raise ParseError("This Word document is damaged or can't be read")

    # (heading, lines) — text before the first heading goes into a section without heading
    sections: list[tuple[str | None, list[str]]] = [(None, [])]
    for block in body:
        if block.tag == f"{W}p":
            text = _paragraph_text(block)
            if not text:
                continue
            if _is_heading(block):
                sections.append((text, []))
            else:
                sections[-1][1].append(text)
        elif block.tag == f"{W}tbl":
            sections[-1][1].extend(_table_rows(block))

    pages: list[ParsedPage] = []
    for heading, lines in sections:
        body_text = normalize_whitespace("\n".join(lines))
        text = "\n".join(part for part in (heading, body_text) if part)
        if text:
            pages.append(ParsedPage(page_number=len(pages) + 1, text=text, heading=heading))

    if not pages:
        raise ParseError("No text found in this Word document")
    return pages
