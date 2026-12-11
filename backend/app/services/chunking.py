import math
from dataclasses import dataclass

from app.services.parsers.base import ParsedPage

# Try to split at the biggest natural boundary first: paragraph → line → sentence → clause → word.
# "" means "no boundary left": cut hard at the size limit (only for very long unbroken text).
DEFAULT_SEPARATORS = ["\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " ", ""]

DEFAULT_CHUNK_SIZE = 1000  # characters (≈ 250 English tokens; the embedding model allows 512)
DEFAULT_CHUNK_OVERLAP = 150  # characters repeated between neighbouring chunks


@dataclass(frozen=True)
class Chunk:
    text: str
    chunk_index: int  # position in the whole document (0, 1, 2, ...)
    page_number: int  # page/section the chunk comes from → citations
    heading: str | None  # section heading (DOCX / web pages), if any


def estimate_tokens(text: str) -> int:
    """Rough rule of thumb: 1 token ≈ 4 characters of English text."""
    return math.ceil(len(text) / 4)


def _split_keeping_separator(text: str, separator: str) -> list[str]:
    """'A. B. C' split on '. ' → ['A. ', 'B. ', 'C'] (punctuation stays with its sentence)."""
    parts = text.split(separator)
    pieces = [part + separator for part in parts[:-1]] + [parts[-1]]
    return [piece for piece in pieces if piece]


def _split_recursive(text: str, chunk_size: int, separators: list[str]) -> list[str]:
    """Break text into pieces that are each at most chunk_size, using the best separator."""
    if len(text) <= chunk_size:
        return [text]

    for index, separator in enumerate(separators):
        if separator == "":
            # Nothing natural left to split on: hard cut
            return [text[start : start + chunk_size] for start in range(0, len(text), chunk_size)]
        if separator in text:
            pieces: list[str] = []
            for piece in _split_keeping_separator(text, separator):
                if len(piece) <= chunk_size:
                    pieces.append(piece)
                else:  # still too big → try the next, smaller separator on this piece only
                    pieces.extend(_split_recursive(piece, chunk_size, separators[index + 1 :]))
            return pieces

    return [text]


def _merge_pieces(pieces: list[str], chunk_size: int, chunk_overlap: int) -> list[str]:
    """
    Glue small pieces back together into chunks of up to chunk_size characters.
    When a chunk is full, the next one starts with the last ~chunk_overlap characters
    of the previous one, so a sentence near the boundary appears in both.
    """
    chunks: list[str] = []
    current: list[str] = []
    current_length = 0

    for piece in pieces:
        if current and current_length + len(piece) > chunk_size:
            chunks.append("".join(current))
            # Drop pieces from the front until only the overlap tail is left and the new piece fits
            while current and (
                current_length > chunk_overlap or current_length + len(piece) > chunk_size
            ):
                current_length -= len(current.pop(0))
        current.append(piece)
        current_length += len(piece)

    if current:
        chunks.append("".join(current))
    return [chunk.strip() for chunk in chunks if chunk.strip()]


def split_text(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    separators: list[str] | None = None,
) -> list[str]:
    """Recursive character splitting (same idea as LangChain's RecursiveCharacterTextSplitter)."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError("chunk_overlap must be at least 0 and smaller than chunk_size")

    pieces = _split_recursive(text, chunk_size, separators or DEFAULT_SEPARATORS)
    return _merge_pieces(pieces, chunk_size, chunk_overlap)


def chunk_pages(
    pages: list[ParsedPage],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[Chunk]:
    """
    Chunk each page separately (a chunk never spans two pages, so citations stay exact)
    and number chunks across the whole document.
    """
    chunks: list[Chunk] = []
    for page in pages:
        for text in split_text(page.text, chunk_size, chunk_overlap):
            if not any(character.isalnum() for character in text):
                continue  # skip leftovers like "-" or "* * *"
            chunks.append(
                Chunk(
                    text=text,
                    chunk_index=len(chunks),
                    page_number=page.page_number,
                    heading=page.heading,
                )
            )
    return chunks
