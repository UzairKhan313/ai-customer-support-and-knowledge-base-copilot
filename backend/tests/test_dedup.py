from app.services.dedup import compute_content_hash, normalize_for_hash
from app.services.parsers.base import ParsedPage


def _hash(*texts: str) -> str:
    return compute_content_hash([ParsedPage(page_number=i, text=t) for i, t in enumerate(texts, 1)])


def test_same_text_with_different_layout_gives_same_hash():
    # Same words, different line breaks, spacing and page split
    assert _hash("Return policy:\n30 days.", "No   refunds on gift cards.") == _hash(
        "Return policy: 30 days. No refunds on gift cards."
    )


def test_any_real_change_gives_a_different_hash():
    assert _hash("No refunds on gift cards.") != _hash("No refunds on gift cards!")


def test_unicode_variants_are_unified():
    assert normalize_for_hash("Our \ufb01le policy") == "Our file policy"  # "ﬁ" ligature


def test_hash_is_sha256_hex():
    value = _hash("anything")
    assert len(value) == 64
    assert all(c in "0123456789abcdef" for c in value)
