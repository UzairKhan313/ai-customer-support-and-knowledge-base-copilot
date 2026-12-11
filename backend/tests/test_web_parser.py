import asyncio

import httpx
import pytest

from app.services import url_safety
from app.services.parsers.base import ParseError
from app.services.parsers.web_parser import extract_main_content, fetch_and_parse_url
from app.services.url_safety import UnsafeUrlError

ARTICLE = """
<html>
  <head><title>Help Center | TechStore</title><script>var tracking = 1;</script></head>
  <body>
    <header><nav><a href="/">Home</a> <a href="/shop">Shop</a></nav></header>
    <div class="cookie-banner" aria-hidden="true">We use cookies</div>
    <main>
      <h1>Return Policy</h1>
      <p>Items can be returned within <b>30 days</b> of delivery, as long as they are unused
         and in the original packaging.</p>
      <ul><li><p>Bring your receipt.</p></li><li>Refunds take 5-7 business days.</li></ul>
      <h2>Shipping</h2>
      <p>Orders ship within 2 business days. Express shipping is available for most items
         in Pakistan and the UAE.</p>
      <table><tr><th>Method</th><th>Price</th></tr><tr><td>Standard</td><td>Free</td></tr></table>
    </main>
    <footer>© 2026 TechStore. All rights reserved.</footer>
  </body>
</html>
"""


@pytest.fixture(autouse=True)
def public_dns(monkeypatch):
    """Tests never touch real DNS: every host name 'resolves' to a public IP."""

    async def fake_resolve(host):
        return ["93.184.216.34"]

    monkeypatch.setattr(url_safety, "resolve_host", fake_resolve)


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


# ---------- Extraction ----------


def test_extract_main_content_keeps_content_and_drops_noise():
    title, pages = extract_main_content(ARTICLE)

    assert title == "Help Center | TechStore"
    assert [page.heading for page in pages] == ["Return Policy", "Shipping"]
    full_text = "\n".join(page.text for page in pages)
    assert "Items can be returned within 30 days of delivery" in full_text
    assert "- Bring your receipt." in full_text
    assert "Standard | Free" in full_text
    for noise in ("Home", "Shop", "cookies", "tracking", "All rights reserved"):
        assert noise not in full_text


def test_article_header_is_kept_but_site_header_removed():
    html = (
        "<body><header>Logo Menu</header><article><header><h1>Warranty</h1></header>"
        "<p>All laptops include a two year warranty covering hardware faults, batteries "
        "and screens, excluding accidental damage and water damage of any kind.</p>"
        "<p>Claims are handled within ten business days by our service team.</p>"
        "</article></body>"
    )
    _, pages = extract_main_content(html)
    assert pages[0].heading == "Warranty"
    assert "Logo" not in pages[0].text


def test_extract_falls_back_to_all_text_for_div_pages():
    html = "<html><body><div>Opening hours</div><div>Mon-Fri 9:00-18:00</div></body></html>"
    _, pages = extract_main_content(html)
    assert pages[0].text == "Opening hours\nMon-Fri 9:00-18:00"


def test_empty_page_raises():
    with pytest.raises(ParseError, match="No readable text"):
        extract_main_content("<html><body><script>x()</script></body></html>")


# ---------- Fetching ----------


def test_fetch_and_parse_follows_safe_redirects():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/faq":
            return httpx.Response(301, headers={"location": "/help/returns"})
        return httpx.Response(200, html=ARTICLE)

    result = asyncio.run(fetch_and_parse_url("https://techstore.example/faq", _client(handler)))

    assert result.url == "https://techstore.example/help/returns"
    assert result.title == "Help Center | TechStore"
    assert result.pages[0].heading == "Return Policy"


def test_redirect_to_private_address_is_blocked():
    # A public page that redirects to the server's own admin panel: classic SSRF trick
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://127.0.0.1:8000/admin"})

    with pytest.raises(UnsafeUrlError):
        asyncio.run(fetch_and_parse_url("https://techstore.example/", _client(handler)))


def test_non_html_content_is_rejected():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"\x89PNG", headers={"content-type": "image/png"})

    with pytest.raises(ParseError, match="doesn't point to a web page"):
        asyncio.run(fetch_and_parse_url("https://techstore.example/logo.png", _client(handler)))


def test_huge_page_is_rejected():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, html="<p>" + "a" * (6 * 1024 * 1024) + "</p>")

    with pytest.raises(ParseError, match="too large"):
        asyncio.run(fetch_and_parse_url("https://techstore.example/", _client(handler)))


def test_http_error_status():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    with pytest.raises(ParseError, match="404"):
        asyncio.run(fetch_and_parse_url("https://techstore.example/missing", _client(handler)))
