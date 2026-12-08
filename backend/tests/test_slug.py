import re

from app.utils.slug import slugify, unique_slug


def test_slugify_basic():
    assert slugify("Tech Store!") == "tech-store"


def test_slugify_collapses_symbols_and_spaces():
    assert slugify("  Uzair's   Workspace -- 2026 ") == "uzair-s-workspace-2026"


def test_slugify_empty_falls_back():
    assert slugify("!!!") == "workspace"


def test_unique_slug_has_random_suffix():
    slug = unique_slug("Tech Store")
    assert re.fullmatch(r"tech-store-[0-9a-f]{6}", slug)
    assert unique_slug("Tech Store") != unique_slug("Tech Store")
