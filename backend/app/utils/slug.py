import re
import secrets


def slugify(text: str) -> str:
    """'Tech Store!' -> 'tech-store'"""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:80] or "workspace"


def unique_slug(text: str) -> str:
    """'Tech Store' -> 'tech-store-a1b2c3' (random suffix → practically never collides)"""
    return f"{slugify(text)}-{secrets.token_hex(3)}"
