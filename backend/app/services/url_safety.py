import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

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


async def ensure_public_url(url: str) -> str:
    """
    Full SSRF check: the URL is well-formed AND its host name resolves only to public IPs.
    (A name like "evil.example.com" can point at 127.0.0.1 — so we check what it resolves to.)
    """
    url = check_url_format(url)
    host = urlsplit(url).hostname or ""
    try:
        addresses = await resolve_host(host)
    except (socket.gaierror, UnicodeError) as exc:
        raise UnsafeUrlError("This website could not be found") from exc
    if not addresses:
        raise UnsafeUrlError("This website could not be found")
    for address in addresses:
        _check_ip(ipaddress.ip_address(address.split("%")[0]))  # strip IPv6 zone ("fe80::1%eth0")
    return url
