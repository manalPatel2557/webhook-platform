"""SSRF bypass attempts against endpoint URL checks (FR-END-02, FR-END-10, T04).

Resolution is faked, so these run without a network and can model DNS rebinding answers.
"""

import socket

import pytest

from webhooks.core.errors import HttpsRequiredError, UrlNotAllowedError
from webhooks.security.ssrf import SsrfGuard

_DNS = {
    "hooks.example.com": ["93.184.216.34"],
    "v6.example.com": ["2606:2800:220:1:248:1893:25c8:1946"],
    "internal.example.com": ["10.0.0.5"],
    "mixed.example.com": ["93.184.216.34", "127.0.0.1"],  # one bad answer is enough
    "metadata.example.com": ["169.254.169.254"],
    "mapped.example.com": ["::ffff:10.0.0.1"],
    "nat64.example.com": ["64:ff9b::a00:5"],  # NAT64 form of 10.0.0.5
    "empty.example.com": [],
}


async def _resolve(host: str, port: int) -> list[str]:
    if host not in _DNS:
        raise socket.gaierror("no such host")
    return _DNS[host]


def _guard(allow_http: bool = False) -> SsrfGuard:
    return SsrfGuard(allow_http=allow_http, resolve=_resolve)


@pytest.mark.parametrize(
    "url",
    [
        "https://hooks.example.com/webhooks",
        "https://hooks.example.com:8443/a?b=c",
        "https://HOOKS.example.com./x",  # case and a trailing dot are the same host
        "https://v6.example.com/",
        "https://93.184.216.34/hook",
        "https://[2606:2800:220:1:248:1893:25c8:1946]/hook",
    ],
)
async def test_public_urls_pass(url: str) -> None:
    [address] = await _guard().check(url)  # the worker connects to this one (no 2nd lookup)
    assert address in {"93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946"}


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("https://internal.example.com/", "private_address"),
        ("https://mixed.example.com/", "private_address"),
        ("https://metadata.example.com/", "private_address"),
        ("https://mapped.example.com/", "private_address"),
        ("https://nat64.example.com/", "private_address"),
        ("https://127.0.0.1/", "private_address"),
        ("https://10.1.2.3/", "private_address"),
        ("https://172.16.0.1/", "private_address"),
        ("https://192.168.1.1/", "private_address"),
        ("https://100.64.0.1/", "private_address"),  # CGNAT
        ("https://169.254.169.254/latest/meta-data", "private_address"),
        ("https://0.0.0.0/", "private_address"),
        ("https://224.0.0.1/", "private_address"),
        ("https://[::1]/", "private_address"),
        ("https://[::]/", "private_address"),
        ("https://[fd00:ec2::254]/", "private_address"),  # AWS IPv6 metadata
        ("https://[fe80::1%25eth0]/", "private_address"),
        ("https://[::ffff:127.0.0.1]/", "private_address"),
        ("https://2130706433/", "ambiguous_ip"),  # 127.0.0.1 as one integer
        ("https://0x7f.0.0.1/", "ambiguous_ip"),
        ("https://0x7f000001/", "ambiguous_ip"),
        ("https://0177.0.0.1/", "ambiguous_ip"),  # octal
        ("https://127.1/", "ambiguous_ip"),
        ("https://user:pw@hooks.example.com/", "userinfo"),
        ("https://hooks.example.com@internal.example.com/", "userinfo"),
        ("ftp://hooks.example.com/", "scheme"),
        ("file:///etc/passwd", "scheme"),
        ("hooks.example.com/x", "scheme"),
        ("https:///path-only", "malformed"),
        ("https://hooks.example.com:99999/", "malformed"),
        ("https://[::1x]/", "malformed"),
        ("https://exa_mple.com/", "bad_host"),
        ("https://bücher.example/", "bad_host"),
        ("https://no-such-host.example/", "unresolvable"),
        ("https://empty.example.com/", "unresolvable"),
        ("https://hooks.example.com/" + "a" * 2048, "too_long"),
    ],
)
async def test_bypass_attempts_are_refused(url: str, code: str) -> None:
    with pytest.raises(UrlNotAllowedError) as refused:
        await _guard().check(url)
    assert refused.value.details is not None
    assert refused.value.details[0]["code"] == code


async def test_http_needs_development_mode() -> None:
    with pytest.raises(HttpsRequiredError):
        await _guard().check("http://hooks.example.com/")
    await _guard(allow_http=True).check("http://hooks.example.com/")


async def test_development_mode_does_not_allow_private_addresses() -> None:
    with pytest.raises(UrlNotAllowedError):
        await _guard(allow_http=True).check("http://127.0.0.1:8080/")


async def test_the_real_resolver_refuses_localhost() -> None:
    with pytest.raises(UrlNotAllowedError) as refused:
        await SsrfGuard(allow_http=False).check("https://localhost/")  # hosts file, no network
    assert refused.value.details is not None
    assert refused.value.details[0]["code"] == "private_address"
