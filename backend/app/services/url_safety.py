"""
SSRF protection for URL documents: the server only ever fetches public internet addresses.

Two layers, both needed:
1. ensure_public_url(): checks a URL before (and at every redirect of) a fetch, so the user
   gets a clear error early.
2. PublicOnlyNetworkBackend: the connection itself. It resolves the host name ONCE, checks
   every address and connects to exactly that checked address. Without it, httpx would do
   its own second DNS lookup, and a hostile DNS server could answer "public IP" to the check
   and "127.0.0.1" to the connection a moment later (DNS rebinding).
"""

import asyncio
import ipaddress
import socket
from collections.abc import Iterable
from urllib.parse import urlsplit

import httpcore
import httpx

from app.services.parsers.base import ParseError

MAX_URL_LENGTH = 2048
_PRIVATE_MESSAGE = "This URL points to a private or local network address, which isn't allowed"
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")


class UnsafeUrlError(ParseError):
    """The URL can't be fetched safely. str(error) is safe to show to the user."""


def _check_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    """Only public internet addresses are allowed (no localhost, 10.x, 192.168.x, 169.254.x...)."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped  # "::ffff:127.0.0.1" is really 127.0.0.1
    if not ip.is_global or ip.is_multicast:
        raise UnsafeUrlError(_PRIVATE_MESSAGE)


def check_url_format(url: str) -> str:
    """Checks that need no network: scheme, host, credentials, obvious local names/IPs."""
    url = url.strip()
    if len(url) > MAX_URL_LENGTH:
        raise UnsafeUrlError("This URL is too long")

    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeUrlError("Only http:// and https:// URLs are supported")
    if not parts.hostname:
        raise UnsafeUrlError("This URL has no website address")
    if parts.username or parts.password:
        raise UnsafeUrlError("URLs containing a username or password aren't allowed")
    try:
        parts.port  # noqa: B018  (accessing .port validates it)
    except ValueError as exc:
        raise UnsafeUrlError("This URL has an invalid port") from exc

    host = parts.hostname.lower().rstrip(".")
    if host == "localhost" or host.endswith(_BLOCKED_SUFFIXES):
        raise UnsafeUrlError(_PRIVATE_MESSAGE)

    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        return url  # a host name: checked after DNS resolution
    _check_ip(literal_ip)
    return url


async def resolve_host(host: str) -> list[str]:
    """DNS lookup (all IPv4/IPv6 addresses). Separate function so tests can replace it."""
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [info[4][0] for info in infos]


async def resolve_public_addresses(host: str) -> list[str]:
    """
    Resolve a host name and return its addresses, but only if EVERY one is public.
    (A name like "evil.example.com" can point at 127.0.0.1, so we check what it resolves to.)
    """
    try:
        literal_ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        literal_ip = None
    if literal_ip is not None:
        _check_ip(literal_ip)
        return [str(literal_ip)]
    try:
        addresses = await resolve_host(host)
    except (socket.gaierror, UnicodeError) as exc:
        raise UnsafeUrlError("This website could not be found") from exc
    if not addresses:
        raise UnsafeUrlError("This website could not be found")
    checked: list[str] = []
    for address in addresses:
        ip = ipaddress.ip_address(address.split("%")[0])  # strip IPv6 zone ("fe80::1%eth0")
        _check_ip(ip)
        if str(ip) not in checked:
            checked.append(str(ip))
    return checked


async def ensure_public_url(url: str) -> str:
    """Full SSRF check: the URL is well-formed AND its host name resolves only to public IPs."""
    url = check_url_format(url)
    await resolve_public_addresses(urlsplit(url).hostname or "")
    return url


# ---------- The connection itself: resolve once, check, connect to that address ----------


class PublicOnlyNetworkBackend(httpcore.AsyncNetworkBackend):
    """
    httpx's network layer, with the DNS lookup done by us. The connection goes to an address
    we have just checked, never to a second lookup's answer. TLS and the Host header still
    use the real host name (httpcore passes it separately), so HTTPS works as normal.
    """

    def __init__(self) -> None:
        self._backend = httpcore.AnyIOBackend()

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[httpcore.SOCKET_OPTION] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        try:
            addresses = await asyncio.wait_for(resolve_public_addresses(host), timeout)
        except TimeoutError as exc:
            raise httpcore.ConnectTimeout("DNS lookup timed out") from exc
        last_error: Exception | None = None
        for address in addresses:  # e.g. IPv6 then IPv4: all of them were checked above
            try:
                return await self._backend.connect_tcp(
                    address, port, timeout, local_address, socket_options
                )
            except httpcore.ConnectError as exc:
                last_error = exc
        assert last_error is not None
        raise last_error

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Iterable[httpcore.SOCKET_OPTION] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        raise UnsafeUrlError(_PRIVATE_MESSAGE)

    async def sleep(self, seconds: float) -> None:
        await self._backend.sleep(seconds)


class PublicOnlyTransport(httpx.AsyncHTTPTransport):
    """An httpx transport whose connections can only reach public addresses."""

    def __init__(self) -> None:
        super().__init__()
        # Same connection pool httpx builds, with our network backend plugged in
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=httpx.create_ssl_context(),
            network_backend=PublicOnlyNetworkBackend(),
        )
