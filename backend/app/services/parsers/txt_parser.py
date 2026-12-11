from app.services.parsers.base import ParsedPage, ParseError
from app.services.parsers.cleaning import clean_text


def decode_text(data: bytes) -> str:
    """
    Text files don't say which encoding they use. Try the likely ones in order:
    UTF-8 (the standard; '-sig' also strips the BOM Notepad sometimes adds),
    then Windows-1252 (old Windows files with é, ü, £, €), then Latin-1, which never fails.
    """
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def parse_txt(data: bytes) -> list[ParsedPage]:
    """A text file has no pages: the whole file is one 'page'."""
    text = clean_text(decode_text(data))
    if not text:
        raise ParseError("This text file is empty")
    return [ParsedPage(page_number=1, text=text)]
