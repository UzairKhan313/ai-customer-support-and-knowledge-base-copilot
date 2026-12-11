from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedPage:
    """Text of one page (or one section, for formats without pages)."""

    page_number: int  # 1-based, as shown to users in citations
    text: str
    heading: str | None = None


class ParseError(Exception):
    """The document can't be turned into text. str(error) is safe to show to the user."""
