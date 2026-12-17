"""The pinned-IP transport against real local servers (FR-END-02, FR-DEL-02, FR-DEL-09, C.8.8).

The server answers on 127.0.0.1 with a certificate for `hooks.example.test`, a name no resolver
knows: a request can only succeed if the transport connects to the given address while using
the URL's host for Host, SNI and the certificate check.
"""

import asyncio
import datetime
import ssl
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from webhooks.domain.retry_classes import ErrorClass
from webhooks.security.http_transport import PinnedTransport

HOST = "hooks.example.test"
Tls = tuple[ssl.SSLContext, ssl.SSLContext]


@dataclass
class Server:
    port: int
    requests: list[bytes] = field(default_factory=list)
    sni: list[str | None] = field(default_factory=list)


class Serve(Protocol):
    async def __call__(self, response: bytes, *, hang: bool = False) -> Server: ...


@pytest.fixture(scope="module")
def tls(tmp_path_factory: pytest.TempPathFactory) -> Tls:
    """(server context, client context that trusts only this self-signed certificate)."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, HOST)])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(HOST)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    folder: Path = tmp_path_factory.mktemp("tls")
    (folder / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (folder / "key.pem").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(folder / "cert.pem", folder / "key.pem")
    client = ssl.create_default_context(cafile=folder / "cert.pem")
    return server, client


@pytest.fixture
async def serve(tls: Tls) -> AsyncIterator[Serve]:
    servers: list[asyncio.Server] = []

    async def start(response: bytes, *, hang: bool = False) -> Server:
        server_ctx = tls[0]
        record = Server(0)

        def sni(_sock: ssl.SSLObject, name: str | None, _ctx: ssl.SSLContext) -> None:
            record.sni.append(name)

        server_ctx.sni_callback = sni

        async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            head = await reader.readuntil(b"\r\n\r\n")
            lines = head.lower().split(b"\r\n")
            length = next((int(x[15:]) for x in lines if x.startswith(b"content-length:")), 0)
            record.requests.append(head + await reader.readexactly(length))
            if hang:
                await asyncio.sleep(30)
            writer.write(response)
            await writer.drain()
            writer.close()

        server = await asyncio.start_server(handle, "127.0.0.1", 0, ssl=server_ctx)
        servers.append(server)
        record.port = server.sockets[0].getsockname()[1]
        return record

    yield start
    for server in servers:
        server.close()


def _transport(tls: Tls, timeout: float = 5.0) -> PinnedTransport:
    return PinnedTransport(timeout=timeout, verify=tls[1])


async def test_posts_to_the_pinned_address_with_the_url_host(
    serve: Serve, tls: Tls, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")  # ignored (FR-END-02)
    server = await serve(b"HTTP/1.1 204 No Content\r\nContent-Length: 0\r\n\r\n")
    url = f"https://{HOST}:{server.port}/hooks?shop=1"
    outcome = await _transport(tls).post(
        url, "127.0.0.1", {"webhook-id": "msg_1"}, b'{"a":1}', capture=False
    )
    assert (outcome.error, outcome.status_code) == (None, 204)
    assert outcome.latency_ms is not None
    [request] = server.requests
    assert request.startswith(b"POST /hooks?shop=1 HTTP/1.1\r\n")
    assert f"host: {HOST}:{server.port}\r\n".encode() in request.lower()
    assert b"webhook-id: msg_1\r\n" in request
    assert request.endswith(b'\r\n\r\n{"a":1}')  # the exact bytes (DB-07)
    assert server.sni == [HOST]


async def test_a_redirect_is_a_failure_and_not_followed(serve: Serve, tls: Tls) -> None:
    server = await serve(
        b"HTTP/1.1 302 Found\r\nLocation: http://169.254.169.254/\r\nContent-Length: 0\r\n\r\n"
    )
    outcome = await _transport(tls).post(
        f"https://{HOST}:{server.port}/", "127.0.0.1", {}, b"{}", capture=False
    )
    assert (outcome.error, outcome.status_code) == (ErrorClass.REDIRECT, 302)
    assert len(server.requests) == 1


async def test_429_keeps_every_retry_after_and_the_date(serve: Serve, tls: Tls) -> None:
    server = await serve(
        b"HTTP/1.1 429 Too Many Requests\r\nRetry-After: 120\r\nRetry-After: 5\r\n"
        b"Date: Sat, 12 Dec 2026 12:00:00 GMT\r\nContent-Length: 4\r\n\r\nslow"
    )
    outcome = await _transport(tls).post(
        f"https://{HOST}:{server.port}/", "127.0.0.1", {}, b"{}", capture=False
    )
    assert (outcome.error, outcome.status_code) == (ErrorClass.HTTP, 429)
    assert outcome.retry_after == ("120", "5")
    assert outcome.response_date == "Sat, 12 Dec 2026 12:00:00 GMT"
    assert outcome.excerpt is None  # the body is not read


async def test_response_headers_keep_allowlist_and_drop_set_cookie(serve: Serve, tls: Tls) -> None:
    import json

    server = await serve(
        b"HTTP/1.1 200 OK\r\nSet-Cookie: sid=secret\r\nX-Request-Id: req_42\r\n"
        b"Content-Type: application/json\r\nContent-Length: 2\r\n\r\n{}"
    )
    outcome = await _transport(tls).post(
        f"https://{HOST}:{server.port}/", "127.0.0.1", {}, b"{}", capture=False
    )
    assert outcome.response_headers is not None
    parsed = json.loads(outcome.response_headers)
    assert parsed == {
        "content-length": "2",
        "content-type": "application/json",
        "x-request-id": "req_42",
    }
    assert "set-cookie" not in parsed


async def test_a_certificate_for_another_name_is_a_tls_failure(serve: Serve, tls: Tls) -> None:
    server = await serve(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n")
    outcome = await _transport(tls).post(
        f"https://other.example.test:{server.port}/", "127.0.0.1", {}, b"{}", capture=False
    )
    assert (outcome.error, outcome.status_code) == (ErrorClass.TLS, None)
    assert server.requests == []


async def test_a_closed_port_is_a_connect_failure(tls: Tls) -> None:
    outcome = await _transport(tls).post(
        f"https://{HOST}:9/", "127.0.0.1", {}, b"{}", capture=False
    )
    assert outcome.error is ErrorClass.CONNECT


async def test_a_slow_receiver_times_out(serve: Serve, tls: Tls) -> None:
    server = await serve(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n", hang=True)
    outcome = await _transport(tls, timeout=0.5).post(
        f"https://{HOST}:{server.port}/", "127.0.0.1", {}, b"{}", capture=False
    )
    assert outcome.error is ErrorClass.TIMEOUT
    assert outcome.latency_ms is not None
    assert outcome.latency_ms < 2000


async def test_capture_reads_at_most_4_kb_and_redacts(serve: Serve, tls: Tls) -> None:
    echo = b"Authorization: Bearer abc\n" + b"x" * 20_000
    server = await serve(
        b"HTTP/1.1 401 Unauthorized\r\nContent-Length: %d\r\n\r\n" % len(echo) + echo
    )
    url = f"https://{HOST}:{server.port}/"
    captured = await _transport(tls).post(url, "127.0.0.1", {}, b"{}", capture=True)
    assert captured.status_code == 401
    assert captured.excerpt is not None
    assert captured.excerpt.startswith("Authorization: Bearer [REDACTED]")
    assert "abc" not in captured.excerpt
    assert len(captured.excerpt.encode()) <= 4096
    off = await _transport(tls).post(url, "127.0.0.1", {}, b"{}", capture=False)
    assert off.excerpt is None  # capture is off by default per tenant (FR-LOG-02)


async def test_a_body_that_breaks_off_keeps_its_status(serve: Serve, tls: Tls) -> None:
    server = await serve(b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\nonly ten b")
    url = f"https://{HOST}:{server.port}/"
    outcome = await _transport(tls).post(url, "127.0.0.1", {}, b"{}", capture=True)
    assert (outcome.error, outcome.status_code, outcome.excerpt) == (None, 200, None)
