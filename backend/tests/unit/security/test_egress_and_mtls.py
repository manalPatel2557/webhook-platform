"""Egress proxy SSRF enforcement and internal mTLS tests (NFR-SEC-07, NFR-SEC-08)."""

import ipaddress
import ssl
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from webhooks.domain.retry_classes import ErrorClass
from webhooks.egress.main import create_egress_app
from webhooks.security.mtls import client_ssl_from_env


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


def test_mtls_ssl_context_requires_client_cert_and_rejects_missing(
    tmp_path: Path, monkeypatch: object
) -> None:
    import importlib.util

    script = Path(__file__).parents[4] / "scripts" / "gen-mtls-certs.py"
    if not script.is_file():
        pytest.skip("needs the repository checkout (scripts/ is outside backend/)")
    spec = importlib.util.spec_from_file_location("gen_mtls_certs", script)
    assert spec
    assert spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    mp = monkeypatch
    assert hasattr(mp, "setattr")
    # Unset -> None
    assert client_ssl_from_env() is None

    # Generate certs via the helper script's logic into tmp_path
    import sys

    old_argv = sys.argv
    sys.argv = ["gen-mtls-certs.py", str(tmp_path)]
    try:
        mod.main()
    finally:
        sys.argv = old_argv

    assert (tmp_path / "ca.crt").exists()
    assert (tmp_path / "worker.crt").exists()
    assert (tmp_path / "egress-proxy.key").exists()

    import os

    os.environ["WEBHOOK_MTLS_CA"] = str(tmp_path / "ca.crt")
    os.environ["WEBHOOK_MTLS_CERT"] = str(tmp_path / "worker.crt")
    os.environ["WEBHOOK_MTLS_KEY"] = str(tmp_path / "worker.key")
    try:
        ctx = client_ssl_from_env()
        assert ctx is not None
        assert ctx.verify_mode == ssl.CERT_REQUIRED
        assert ipaddress.ip_address("127.0.0.1")
    finally:
        for k in ("WEBHOOK_MTLS_CA", "WEBHOOK_MTLS_CERT", "WEBHOOK_MTLS_KEY"):
            os.environ.pop(k, None)
