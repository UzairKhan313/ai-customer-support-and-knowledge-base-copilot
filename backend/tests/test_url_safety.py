import asyncio
import socket

import pytest

from app.services import url_safety
from app.services.url_safety import UnsafeUrlError, check_url_format, ensure_public_url


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",  # only http(s)
        "javascript:alert(1)",
        "http://localhost:8000/admin",  # the server itself
        "http://api.localhost/",
        "http://127.0.0.1/",
        "http://10.0.0.5/internal",  # private network
        "http://192.168.1.1/router",
        "http://169.254.169.254/latest/meta-data/",  # cloud metadata (steals credentials!)
        "http://[::1]/",  # IPv6 localhost
        "http://[::ffff:127.0.0.1]/",  # IPv4 hidden inside IPv6
        "http://db.internal/",
        "http://user:secret@example.com/",  # credentials in URL
        "http://example.com:99999/",  # invalid port
    ],
)
def test_unsafe_urls_are_rejected_without_network(url):
    with pytest.raises(UnsafeUrlError):
        check_url_format(url)


def test_public_url_passes(monkeypatch):
    async def fake_resolve(host):
        return ["93.184.216.34"]

    monkeypatch.setattr(url_safety, "resolve_host", fake_resolve)
    assert asyncio.run(ensure_public_url(" https://example.com/faq ")) == "https://example.com/faq"


def test_host_resolving_to_private_ip_is_rejected(monkeypatch):
    # "evil.example" looks public, but its DNS record points at localhost
    async def fake_resolve(host):
        return ["93.184.216.34", "127.0.0.1"]

    monkeypatch.setattr(url_safety, "resolve_host", fake_resolve)
    with pytest.raises(UnsafeUrlError, match="private"):
        asyncio.run(ensure_public_url("https://evil.example/"))


def test_unknown_host(monkeypatch):
    async def fake_resolve(host):
        raise socket.gaierror("not found")

    monkeypatch.setattr(url_safety, "resolve_host", fake_resolve)
    with pytest.raises(UnsafeUrlError, match="could not be found"):
        asyncio.run(ensure_public_url("https://no-such-site.example/"))
