"""Endpoint URL checks against SSRF (FR-END-02, FR-END-10, threat T04).

Run when a URL is saved and, from M4, before every attempt (the worker then connects to the
checked address, never resolving the name twice). A URL is refused unless:
  - its scheme is https (http only in development mode),
  - it has no userinfo and a valid port,
  - its host is a DNS name or a canonical IP literal; ambiguous IPv4 spellings such as
    `2130706433`, `0x7f.1`, `0177.0.0.1` or `127.1` are refused, because resolvers and HTTP
    clients disagree about what they mean,
  - every address the host resolves to is public.
"""

import asyncio
import ipaddress
import re
import socket
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from webhooks.core.errors import HttpsRequiredError, UrlNotAllowedError
from webhooks.domain.endpoints import MAX_URL_LENGTH

Address = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolver = Callable[[str, int], Awaitable[list[str]]]

# Public by `is_global`, but able to carry an IPv4 address inside, private ones included
_EMBEDDING = [
    ipaddress.ip_network("64:ff9b::/96"),  # NAT64
    ipaddress.ip_network("64:ff9b:1::/48"),  # local-use NAT64
    ipaddress.ip_network("2002::/16"),  # 6to4
]

_LABEL = re.compile(r"(?!-)[a-z0-9-]{1,63}(?<!-)")
_NUMERIC_LOOKING = re.compile(r"[0-9]+|0x[0-9a-f]*")  # a last label no real TLD can be


async def system_resolver(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


def is_public(address: Address) -> bool:
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return is_public(address.ipv4_mapped)  # ::ffff:10.0.0.1 is 10.0.0.1
    if address.is_multicast or any(address in net for net in _EMBEDDING):
        return False
    # is_global excludes private, loopback, link-local (169.254.169.254 metadata included),
    # CGNAT 100.64/10, unspecified, reserved, documentation and unique-local fd00::/8
    return address.is_global


def _refuse(code: str, message: str) -> UrlNotAllowedError:
    return UrlNotAllowedError(message, [{"field": "url", "code": code, "message": message}])


class SsrfGuard:
    def __init__(
        self,
        *,
        allow_http: bool,
        resolve: Resolver = system_resolver,
        allow_private: bool = False,  # only for a URL the operator set, never a tenant's
    ) -> None:
        self._allow_http = allow_http
        self._resolve = resolve
        self._allow_private = allow_private

    async def check(self, url: str) -> list[str]:
        """The public addresses of the URL's host; the worker connects to one of them."""
        host, port, literal = self._parse(url)
        if literal is not None:
            addresses: list[Address] = [literal]
        else:
            try:
                found = await self._resolve(host, port)
            except (OSError, UnicodeError) as exc:  # socket.gaierror is an OSError
                raise _refuse("unresolvable", "The host name does not resolve.") from exc
            addresses = [ipaddress.ip_address(a.split("%")[0]) for a in found]  # drop zone IDs
            if not addresses:
                raise _refuse("unresolvable", "The host name does not resolve.")
        if not self._allow_private and not all(is_public(a) for a in addresses):
            raise _refuse("private_address", "The host resolves to a non-public address.")
        return [str(a) for a in addresses]

    def _parse(self, url: str) -> tuple[str, int, Address | None]:
        """(host, port, IP literal or None) of a URL that passes the static checks."""
        if len(url) > MAX_URL_LENGTH:
            raise _refuse("too_long", f"Use at most {MAX_URL_LENGTH} characters.")
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError as exc:  # bad port, bad bracketed IPv6
            raise _refuse("malformed", "The URL is malformed.") from exc
        if parts.scheme == "http" and not self._allow_http:
            raise HttpsRequiredError("Endpoint URLs must use https.")
        if parts.scheme not in ("https", "http"):
            raise _refuse("scheme", "Use an https URL.")
        if parts.username is not None or parts.password is not None:
            raise _refuse("userinfo", "The URL must not contain a user name or password.")
        host = (parts.hostname or "").rstrip(".")  # hostname is lowercased by urlsplit
        if not host:
            raise _refuse("malformed", "The URL has no host.")
        port = port or (443 if parts.scheme == "https" else 80)
        if ":" in host:  # urlsplit only yields ':' in a host for a bracketed IPv6 literal
            try:
                return host, port, ipaddress.IPv6Address(host)
            except ValueError as exc:
                raise _refuse("malformed", "The IPv6 address is malformed.") from exc
        labels = host.split(".")
        if _NUMERIC_LOOKING.fullmatch(labels[-1]):
            try:
                v4 = ipaddress.IPv4Address(host)  # rejects octal, hex, short and integer forms
            except ValueError as exc:
                raise _refuse("ambiguous_ip", "Write IP addresses as four decimal parts.") from exc
            return host, port, v4
        if not all(_LABEL.fullmatch(label) for label in labels):
            raise _refuse("bad_host", "The host must be an ASCII DNS name or an IP address.")
        return host, port, None
