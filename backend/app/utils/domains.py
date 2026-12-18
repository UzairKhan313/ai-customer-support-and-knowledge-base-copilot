"""M45: which websites may use an assistant's widget."""

import re
from urllib.parse import urlsplit

# One DNS label: letters, digits and hyphens, not starting or ending with a hyphen
_LABEL = r"(?!-)[a-z0-9-]{1,63}(?<!-)"
_HOSTNAME = re.compile(rf"^(\*\.)?({_LABEL}\.)*{_LABEL}$")


def normalize_domain(value: str) -> str:
    """
    "https://www.TechStore.com/help" → "www.techstore.com". A leading "*." allows every
    subdomain. Ports and paths are dropped: a site is allowed as a whole.
    Raises ValueError for anything that isn't a hostname.
    """
    text = value.strip().lower()
    if "://" in text:
        text = urlsplit(text).hostname or ""
    else:
        text = text.split("/", 1)[0].split(":", 1)[0]  # "shop.com:8080/x" → "shop.com"
    text = text.rstrip(".")
    if not text or len(text) > 253 or not _HOSTNAME.match(text):
        raise ValueError(f"{value.strip() or 'An empty value'} isn't a website address")
    if text.startswith("*.") and "." not in text[2:]:
        raise ValueError(f"{value.strip()} is too broad: use something like *.yoursite.com")
    return text


def host_is_allowed(host: str, allowed_domains: list[str]) -> bool:
    """Exact match, or any subdomain of a "*.example.com" entry (and example.com itself)."""
    host = host.lower().rstrip(".")
    for domain in allowed_domains:
        if domain.startswith("*."):
            base = domain[2:]
            if host == base or host.endswith("." + base):
                return True
        elif host == domain:
            return True
    return False


def origin_host(origin: str) -> str | None:
    """'https://shop.com:8443' → 'shop.com' (None if it isn't an http(s) origin)."""
    parts = urlsplit(origin.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return parts.hostname


def same_origin(a: str, b: str) -> bool:
    """Scheme, host and port all equal ('http://localhost:3000' == 'http://localhost:3000/')."""
    first, second = urlsplit(a.strip().rstrip("/")), urlsplit(b.strip().rstrip("/"))
    return (first.scheme, first.hostname, first.port) == (
        second.scheme,
        second.hostname,
        second.port,
    )
