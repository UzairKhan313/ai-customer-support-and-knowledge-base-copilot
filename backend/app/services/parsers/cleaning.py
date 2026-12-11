import re
from collections import Counter

# "infor-\nmation" → "information" (only when a lowercase letter continues the word)
_HYPHEN_BREAK = re.compile(r"([a-z])-\n([a-z])")
_SPACES = re.compile(r"[ \t\u00a0\u200b]+")  # spaces, tabs, non-breaking & zero-width spaces
_MANY_NEWLINES = re.compile(r"\n{3,}")
_DIGITS = re.compile(r"\d+")
_LIST_ITEM = re.compile(r"^\s*([-•*▪●◦]|\d+[.)])\s")


def normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _SPACES.sub(" ", text)
    lines = [line.strip() for line in text.split("\n")]
    return _MANY_NEWLINES.sub("\n\n", "\n".join(lines)).strip()


def fix_hyphenation(text: str) -> str:
    return _HYPHEN_BREAK.sub(r"\1\2", text)


def unwrap_lines(text: str) -> str:
    """
    PDFs break lines at the page edge, mid-sentence. Join a line with the next one when
    the sentence clearly continues (no ending punctuation, next starts lowercase).
    Paragraph breaks (blank lines) and list items are kept.
    """
    lines = text.split("\n")
    result: list[str] = []
    for line in lines:
        previous = result[-1] if result else ""
        continues = (
            previous
            and line
            and previous[-1] not in ".!?:;"
            and line[0].islower()
            and not _LIST_ITEM.match(line)
        )
        if continues:
            result[-1] = f"{previous} {line}"
        else:
            result.append(line)
    return "\n".join(result)


def clean_text(text: str) -> str:
    """Full cleaning pipeline for one page of extracted text."""
    text = normalize_whitespace(text)
    text = fix_hyphenation(text)
    text = unwrap_lines(text)
    return text.strip()


def _line_signature(line: str) -> str:
    """'Page 3 of 10' and 'Page 4 of 10' → same signature 'page # of #'."""
    return _DIGITS.sub("#", line.strip().lower())


def _edge_lines(page: str, edge: int) -> list[str]:
    """Headers/footers live at the top or bottom of a page: only those lines are candidates."""
    lines = [line for line in page.split("\n") if line.strip()]
    return lines[:edge] + lines[-edge:]


def remove_repeated_lines(
    pages: list[str], min_pages: int = 3, ratio: float = 0.5, edge: int = 1
) -> list[str]:
    """
    Remove headers/footers: short lines at the top/bottom of pages that repeat on at least
    `ratio` of the pages (company name on every page, "Page 3 of 10", ...).
    Needs at least `min_pages` pages to be sure it's really a header, not normal text.
    """
    if len(pages) < min_pages:
        return pages

    counts: Counter[str] = Counter()
    for page in pages:
        signatures = {_line_signature(line) for line in _edge_lines(page, edge)}
        counts.update(sig for sig in signatures if len(sig) <= 100)

    threshold = max(min_pages, int(len(pages) * ratio))
    repeated = {sig for sig, count in counts.items() if count >= threshold}
    if not repeated:
        return pages

    cleaned: list[str] = []
    for page in pages:
        lines = page.split("\n")
        edges = set(_edge_lines(page, edge))
        cleaned.append(
            "\n".join(
                line for line in lines if not (line in edges and _line_signature(line) in repeated)
            )
        )
    return cleaned
