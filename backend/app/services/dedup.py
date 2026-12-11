import hashlib
import re
import unicodedata

from app.services.parsers.base import ParsedPage

_WHITESPACE = re.compile(r"\s+")


def normalize_for_hash(text: str) -> str:
    """Make 'the same content' produce the same string: unify Unicode forms and whitespace."""
    text = unicodedata.normalize("NFKC", text)  # "ﬁ" → "fi", full-width "Ａ" → "A", ...
    return _WHITESPACE.sub(" ", text).strip()


def compute_content_hash(pages: list[ParsedPage]) -> str:
    """SHA-256 of a document's normalized text (page/section boundaries are ignored)."""
    text = normalize_for_hash(" ".join(page.text for page in pages))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
