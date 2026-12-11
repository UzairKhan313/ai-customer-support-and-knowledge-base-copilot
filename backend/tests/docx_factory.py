"""Build small, real .docx files in memory for tests (a .docx is just a ZIP of XML)."""

import zipfile
from io import BytesIO
from xml.sax.saxutils import escape

_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _paragraph(text: str, style: str | None = None) -> str:
    properties = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f'<w:p>{properties}<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'


def _table(rows: list[list[str]]) -> str:
    xml_rows = "".join(
        "<w:tr>" + "".join(f"<w:tc>{_paragraph(cell)}</w:tc>" for cell in row) + "</w:tr>"
        for row in rows
    )
    return f"<w:tbl>{xml_rows}</w:tbl>"


def make_docx(blocks: list[tuple[str, str | list[list[str]]]]) -> bytes:
    """
    make_docx([("heading", "Returns"), ("p", "Within 30 days."), ("table", [["A", "B"]])])
    """
    parts: list[str] = []
    for kind, content in blocks:
        if kind == "heading":
            parts.append(_paragraph(str(content), style="Heading1"))
        elif kind == "p":
            parts.append(_paragraph(str(content)))
        elif kind == "table":
            parts.append(_table(content))  # type: ignore[arg-type]
    body = "".join(parts)
    xml = f'<?xml version="1.0"?><w:document xmlns:w="{_NS}"><w:body>{body}</w:body></w:document>'
    return zip_with_document_xml(xml.encode())


def zip_with_document_xml(xml: bytes) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return buffer.getvalue()
