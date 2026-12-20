from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup, Tag
from fastapi.concurrency import run_in_threadpool

from app.services.parsers.base import ParsedPage, ParseError
from app.services.parsers.cleaning import normalize_whitespace
from app.services.parsers.txt_parser import parse_txt
from app.services.url_safety import PublicOnlyTransport, ensure_public_url

USER_AGENT = "AISupportCopilotBot/0.1 (knowledge base ingestion)"
TIMEOUT = httpx.Timeout(15.0, connect=5.0)
MAX_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 5
_ALLOWED_TYPES = {"text/html", "application/xhtml+xml", "text/plain"}

# Page parts that are never "content": scripts, menus, forms, side bars...
_NOISE_TAGS = (
    "script style noscript template svg iframe canvas form button select nav aside".split()
)
# Site-wide header/footer (logo, links, copyright) — but NOT an article's own <header>
_PAGE_CHROME = ["header", "footer"]
_NOISE_SELECTORS = (
    '[role="navigation"], [role="banner"], [role="contentinfo"], [aria-hidden="true"], [hidden]'
)
_SECTION_HEADINGS = {"h1", "h2", "h3"}
_BLOCKS = ["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "tr", "pre", "blockquote", "dt", "dd"]
_MIN_STRUCTURED_CHARS = 200  # less than this → page probably uses <div>s, fall back to all text


@dataclass(frozen=True)
class FetchedPage:
    url: str  # final URL after redirects
    content_type: str
    body: bytes


@dataclass(frozen=True)
class ParsedWebPage:
    url: str
    title: str | None
    pages: list[ParsedPage]


# ---------- Fetching (with SSRF protection) ----------


async def fetch_url(url: str, client: httpx.AsyncClient | None = None) -> FetchedPage:
    """
    Download a web page safely: every redirect hop is re-checked (a public page could
    redirect to http://127.0.0.1/admin), and the connection itself only reaches the public
    address it checked (no DNS rebinding). Plus a timeout, a size limit and a content-type check.
    """
    owns_client = client is None
    client = client or httpx.AsyncClient(
        transport=PublicOnlyTransport(),  # connects only to the addresses it has checked
        trust_env=False,  # no HTTP(S)_PROXY from the environment: a proxy would do its own DNS
        timeout=TIMEOUT,
        follow_redirects=False,
        headers={"User-Agent": USER_AGENT},
    )
    try:
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            current = await ensure_public_url(current)  # SSRF check on EVERY hop
            async with client.stream("GET", current) as response:
                if response.is_redirect:
                    current = str(response.url.join(response.headers["location"]))
                    continue
                if response.status_code >= 400:
                    raise ParseError(f"The website returned an error ({response.status_code})")

                content_type = (
                    response.headers.get("content-type", "").split(";")[0].strip().lower()
                )
                if content_type not in _ALLOWED_TYPES:
                    raise ParseError("This URL doesn't point to a web page (HTML or plain text)")

                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise ParseError("This page is too large (max 5 MB)")
                return FetchedPage(url=current, content_type=content_type, body=bytes(body))
        raise ParseError("This URL redirects too many times")
    except httpx.TimeoutException as exc:
        raise ParseError("The website took too long to respond") from exc
    except httpx.HTTPError as exc:
        raise ParseError("The website could not be reached") from exc
    finally:
        if owns_client:
            await client.aclose()


# ---------- Extracting the main content ----------


def _page_title(soup: BeautifulSoup) -> str | None:
    og_title = soup.find("meta", attrs={"property": "og:title"})
    if isinstance(og_title, Tag) and og_title.get("content"):
        return str(og_title["content"]).strip()[:500] or None
    if soup.title and soup.title.string:
        return soup.title.string.strip()[:500] or None
    h1 = soup.find("h1")
    return h1.get_text(" ", strip=True)[:500] if h1 else None


def _block_text(element: Tag) -> str:
    if element.name == "tr":
        cells = [cell.get_text(" ", strip=True) for cell in element.find_all(["td", "th"])]
        return " | ".join(cell for cell in cells if cell)
    text = element.get_text(" ", strip=True)
    return f"- {text}" if element.name == "li" and text else text


def extract_main_content(html: bytes | str) -> tuple[str | None, list[ParsedPage]]:
    """
    Turn HTML into (title, sections). Removes menus/scripts/footers, prefers <main>/<article>,
    and splits into sections at h1-h3 headings (like DOCX). Pure function: easy to test.
    """
    soup = BeautifulSoup(html, "html.parser")  # built-in parser: pure Python
    title = _page_title(soup)

    for noise in soup.find_all(_NOISE_TAGS):
        noise.decompose()
    for chrome in soup.find_all(_PAGE_CHROME):
        if chrome.find_parent(["main", "article"]) is None:
            chrome.decompose()
    for noise in soup.select(_NOISE_SELECTORS):
        noise.decompose()

    root = (
        soup.find("main")
        or soup.find("article")
        or soup.find(attrs={"role": "main"})
        or soup.body
        or soup
    )

    sections: list[tuple[str | None, list[str]]] = [(None, [])]
    for element in root.find_all(_BLOCKS):
        if element.find_parent(_BLOCKS):  # e.g. <p> inside <li>: already part of the parent
            continue
        text = _block_text(element)
        if not text:
            continue
        if element.name in _SECTION_HEADINGS:
            sections.append((text, []))
        else:
            sections[-1][1].append(text)

    structured_chars = sum(len(line) for _, lines in sections for line in lines)
    if structured_chars < _MIN_STRUCTURED_CHARS:
        # Page built from plain <div>s: take all visible text as one section instead
        sections = [(None, [root.get_text("\n", strip=True)])]

    pages: list[ParsedPage] = []
    for heading, lines in sections:
        body_text = normalize_whitespace("\n".join(lines))
        text = "\n".join(part for part in (heading, body_text) if part)
        if text:
            pages.append(ParsedPage(page_number=len(pages) + 1, text=text, heading=heading))

    if not pages:
        raise ParseError("No readable text found on this page")
    return title, pages


async def fetch_and_parse_url(url: str, client: httpx.AsyncClient | None = None) -> ParsedWebPage:
    """Fetch + extract. Used by the worker for URL documents (M29)."""
    page = await fetch_url(url, client)
    if page.content_type == "text/plain":
        return ParsedWebPage(url=page.url, title=None, pages=parse_txt(page.body))
    # Parsing big HTML is CPU work → thread, so the event loop isn't blocked
    title, pages = await run_in_threadpool(extract_main_content, page.body)
    return ParsedWebPage(url=page.url, title=title, pages=pages)
