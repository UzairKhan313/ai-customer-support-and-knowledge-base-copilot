"""
SSRF via DNS rebinding (security report, 2026-12-20): the URL check and the connection must
use the SAME DNS answer. A hostile DNS server can answer "public IP" when we check and
"127.0.0.1" a moment later when we connect; the connection must never reach that address.

These tests run a real HTTP server on 127.0.0.1 as the "internal service" an attacker wants.
"""

import asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.services import url_safety
from app.services.parsers.web_parser import fetch_url
from app.services.url_safety import (
    PublicOnlyNetworkBackend,
    PublicOnlyTransport,
    UnsafeUrlError,
    resolve_public_addresses,
)

PUBLIC_IP = "93.184.216.34"


@pytest.fixture
def internal_service():
    """A local web server standing in for cloud metadata / an internal admin page."""
    seen: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (http.server's naming)
            seen.append(self.headers.get("Host", ""))
            body = b"<html><body><main><p>internal secret credentials</p></main></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # keep test output quiet
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1], seen
    server.shutdown()
    server.server_close()


def _dns(monkeypatch, *answers: list[str]) -> list[str]:
    """Fake DNS: returns the given answers in turn (the last one repeats). Records lookups."""
    lookups: list[str] = []

    async def fake_resolve(host: str) -> list[str]:
        lookups.append(host)
        return answers[min(len(lookups), len(answers)) - 1]

    monkeypatch.setattr(url_safety, "resolve_host", fake_resolve)
    return lookups


def test_dns_rebinding_never_reaches_the_internal_address(monkeypatch, internal_service):
    port, seen = internal_service
    # 1st answer (the URL check): public. Every later answer: the internal server.
    _dns(monkeypatch, [PUBLIC_IP], ["127.0.0.1"])

    with pytest.raises(UnsafeUrlError):
        asyncio.run(fetch_url(f"http://rebind.attacker.test:{port}/"))

    assert seen == []  # the internal server was never contacted


def test_the_connection_goes_to_the_address_that_was_checked(monkeypatch, internal_service):
    """
    Allow loopback for this one test, so we can see WHERE the connection goes: to the
    checked address, with the original host name kept in the Host header.
    """
    port, seen = internal_service
    real_check = url_safety._check_ip

    def allow_loopback(ip):
        if not ip.is_loopback:
            real_check(ip)

    monkeypatch.setattr(url_safety, "_check_ip", allow_loopback)
    lookups = _dns(monkeypatch, ["127.0.0.1"])

    page = asyncio.run(fetch_url(f"http://docs.example.test:{port}/help"))

    assert b"internal secret" in page.body
    assert seen == [f"docs.example.test:{port}"]  # Host header: the real name, not the IP
    # One lookup for the early URL check, one for the connection, which used its own answer
    assert lookups == ["docs.example.test", "docs.example.test"]


def test_a_mixed_answer_is_refused(monkeypatch):
    """One private address among public ones is enough to refuse: we can't pick safely."""
    _dns(monkeypatch, [PUBLIC_IP, "10.0.0.5"])

    with pytest.raises(UnsafeUrlError):
        asyncio.run(resolve_public_addresses("mixed.example.test"))


@pytest.mark.parametrize("host", ["127.0.0.1", "169.254.169.254", "::1", "10.1.2.3"])
def test_the_backend_refuses_private_ip_literals(host):
    backend = PublicOnlyNetworkBackend()

    with pytest.raises(UnsafeUrlError):
        asyncio.run(backend.connect_tcp(host, 80, timeout=1))


def test_unix_sockets_are_refused():
    with pytest.raises(UnsafeUrlError):
        asyncio.run(PublicOnlyNetworkBackend().connect_unix_socket("/var/run/docker.sock"))


def test_the_transport_really_uses_the_safe_backend():
    """Guards the wiring: if a future httpx changes its internals, this fails loudly."""
    transport = PublicOnlyTransport()

    assert isinstance(transport._pool._network_backend, PublicOnlyNetworkBackend)
