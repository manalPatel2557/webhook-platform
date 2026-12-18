"""Egress proxy SSRF enforcement and internal mTLS tests (NFR-SEC-07, NFR-SEC-08)."""

import asyncio
import os
import ssl
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from webhooks.core.errors import UrlNotAllowedError
from webhooks.domain.retry_classes import ErrorClass
from webhooks.egress.main import create_egress_app
from webhooks.security.http_transport import EgressResolver
from webhooks.security.mtls import client_ssl_from_env, server_ssl_kwargs_from_env
from webhooks.security.s3_client import HttpxObjectStorage
from webhooks.security.ssrf import SsrfGuard


async def _private_resolver(host: str, port: int) -> list[str]:
    if host == "internal.local":
        return ["10.0.0.12"]
    return ["93.184.216.34"]


def test_egress_proxy_refuses_private_ip_and_metadata_targets() -> None:
    app = create_egress_app(allow_http=True, resolve=_private_resolver)
    with TestClient(app) as client:
        ssrf = client.post(
            "/forward",
            json={
                "url": "http://169.254.169.254/latest/meta-data/",
                "headers": {"webhook-id": "msg_1"},
                "body_b64": "e30=",
            },
        )
        assert ssrf.status_code == 200
        assert ssrf.json()["error"] == ErrorClass.SSRF_BLOCKED.value

        dns_priv = client.post(
            "/forward",
            json={
                "url": "https://internal.local/hook",
                "headers": {"webhook-id": "msg_2"},
                "body_b64": "e30=",
            },
        )
        assert dns_priv.json()["error"] == ErrorClass.SSRF_BLOCKED.value


async def test_signed_s3_requests_go_through_the_proxy_without_the_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """NFR-SEC-07, FR-DST-02: the worker signs, the proxy checks the address and sends."""
    sent: list[tuple[str, str, str, dict[str, str], bytes]] = []

    class _Sender(HttpxObjectStorage):
        async def send_signed(
            self,
            method: str,
            url: str,
            address: str,
            headers: dict[str, str],
            body: bytes,
            limit: int,
        ) -> tuple[httpx.Response, bytes]:
            sent.append((method, url, address, headers, body))
            return httpx.Response(200, headers={"content-length": "3"}), b"abc"[:limit]

    app = create_egress_app(resolve=_private_resolver, storage=_Sender())
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_config=None))
    running = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    storage = HttpxObjectStorage(egress_proxy_url=f"http://127.0.0.1:{port}")
    where = {
        "bucket": "b",
        "region": "r",
        "access_key": "AK",
        "secret_key": "top-secret",
        "key": "k",
    }
    try:
        done = await storage.put_object(
            "https://s3.example.com", "93.184.216.34", body=b"{}", metadata={"a": "b"}, **where
        )
        assert (done.status_code, done.error) == (200, None)
        assert (
            await storage.get_object("https://s3.example.com", "93.184.216.34", **where) == b"abc"
        )
        assert await storage.head_object("https://s3.example.com", "93.184.216.34", **where) == 3
        private = await storage.put_object(
            "https://internal.local", "93.184.216.34", body=b"{}", metadata={}, **where
        )
        assert private.error is ErrorClass.SSRF_BLOCKED  # judged again by the proxy
    finally:
        server.should_exit = True
        await running
    assert [(m, u, a) for m, u, a, _, _ in sent] == [
        (m, "https://s3.example.com/b/k", "93.184.216.34") for m in ("PUT", "GET", "HEAD")
    ]
    assert "top-secret" not in repr(sent)
    down = await storage.put_object(
        "https://s3.example.com", "93.184.216.34", body=b"{}", metadata={}, **where
    )
    assert down.error is ErrorClass.CONNECT


@pytest.fixture(scope="module")
def pki(tmp_path_factory: pytest.TempPathFactory) -> Callable[[str], Path]:
    """Runs scripts/gen-mtls-certs.py into a folder of that name (again, if it exists)."""
    script = Path(__file__).parents[4] / "scripts" / "gen-mtls-certs.py"
    if not script.is_file():
        pytest.skip("needs the repository checkout (scripts/ is outside backend/)")
    base = tmp_path_factory.mktemp("pki")

    def run(name: str) -> Path:
        subprocess.run([sys.executable, str(script), str(base / name)], check=True)  # noqa: S603
        return base / name

    return run


def _use(monkeypatch: pytest.MonkeyPatch, folder: Path) -> None:
    monkeypatch.setenv("WEBHOOK_MTLS_CA", str(folder / "ca.crt"))
    monkeypatch.setenv("WEBHOOK_MTLS_CERT", str(folder / "tls.crt"))
    monkeypatch.setenv("WEBHOOK_MTLS_KEY", str(folder / "tls.key"))


def test_mtls_ssl_context_requires_client_cert_and_rejects_missing(
    pki: Callable[[str], Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert client_ssl_from_env() is None  # unset
    _use(monkeypatch, pki("a") / "worker")
    ctx = client_ssl_from_env()
    assert ctx is not None
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname


def test_each_service_gets_its_own_private_key_and_never_the_cas(
    pki: Callable[[str], Path],
) -> None:
    out = pki("a")
    services = [d for d in out.iterdir() if d.name != "ca"]
    assert {f.name for d in services for f in d.iterdir() if d.name != "kafka"} == {
        "ca.crt",
        "tls.crt",
        "tls.key",
    }
    assert len({(d / "tls.key").read_bytes() for d in services}) == len(services)
    if os.name == "posix":
        private = [d / "tls.key" for d in services] + [out / "kafka" / "keystore.pem"]
        assert {f.stat().st_mode & 0o777 for f in private} == {0o400}
        assert (out / "ca" / "ca.key").stat().st_mode & 0o777 == 0o600


def test_rerun_keeps_current_certificates_and_replaces_what_is_missing(
    pki: Callable[[str], Path],
) -> None:
    out = pki("rerun")
    ca, worker, caddy = (
        out / "ca" / "ca.crt",
        out / "worker" / "tls.crt",
        out / "caddy" / "tls.crt",
    )
    before = [f.read_bytes() for f in (ca, worker, caddy)]
    worker.unlink()
    pki("rerun")
    assert (ca.read_bytes(), caddy.read_bytes()) == (before[0], before[2])
    assert worker.read_bytes() != before[1]

    ca.unlink()  # a new CA: every certificate it did not sign is replaced
    pki("rerun")
    assert caddy.read_bytes() != before[2]
    assert (out / "caddy" / "ca.crt").read_bytes() == ca.read_bytes()


async def test_egress_proxy_looks_names_up_only_for_holders_of_an_internal_certificate(
    pki: Callable[[str], Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    ours, other = pki("a"), pki("other-ca")
    _use(monkeypatch, ours / "egress-proxy")
    config = uvicorn.Config(
        create_egress_app(resolve=_private_resolver),
        port=0,
        log_config=None,
        **server_ssl_kwargs_from_env(),  # type: ignore[arg-type]
    )
    server = uvicorn.Server(config)
    running = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        _use(monkeypatch, ours / "worker")
        resolver = EgressResolver(f"https://localhost:{port}", client_ssl_from_env())
        guard = SsrfGuard(allow_http=False, resolve=resolver)
        assert await guard.check("https://hooks.example.com/x") == ["93.184.216.34"]
        with pytest.raises(UrlNotAllowedError):
            await guard.check("https://internal.local/x")  # the guard still judges the address

        no_cert = ssl.create_default_context(cafile=str(ours / "worker" / "ca.crt"))
        wrong_ca = ssl.create_default_context(cafile=str(ours / "worker" / "ca.crt"))
        wrong_ca.load_cert_chain(other / "worker" / "tls.crt", other / "worker" / "tls.key")
        for context in (no_cert, wrong_ca):
            with pytest.raises(OSError, match="egress proxy lookup failed"):
                await EgressResolver(f"https://localhost:{port}", context)("a.example", 443)
        with pytest.raises(OSError, match="egress proxy lookup failed"):
            await EgressResolver(f"http://localhost:{port}", None)("a.example", 443)
    finally:
        server.should_exit = True
        await running
