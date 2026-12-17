#!/usr/bin/env python3
"""Generate internal ECDSA P-256 CA and mutual-TLS certificates (NFR-SEC-08, zero cost).

Usage:
    python scripts/gen-mtls-certs.py [output-dir]
Creates ca.crt + ca.key and signed leaf cert/key pairs for postgres, valkey, ingestion-api,
management-api, worker, egress-proxy, and caddy.
"""

import ipaddress
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

SERVICES = [
    ("postgres", ["postgres", "localhost", "127.0.0.1"]),
    ("valkey", ["valkey", "localhost", "127.0.0.1"]),
    ("ingestion-api", ["ingestion-api", "localhost"]),
    ("management-api", ["management-api", "localhost"]),
    ("worker", ["worker", "localhost"]),
    ("egress-proxy", ["egress-proxy", "localhost", "127.0.0.1"]),
    ("caddy", ["caddy", "localhost"]),
]


def _san(hosts: list[str]) -> x509.SubjectAlternativeName:
    names: list[x509.GeneralName] = []
    for h in hosts:
        try:
            names.append(x509.IPAddress(ipaddress.ip_address(h)))
        except ValueError:
            names.append(x509.DNSName(h))
    return x509.SubjectAlternativeName(names)


def _write_pem(path: Path, data: bytes, mode: int) -> None:
    path.write_bytes(data)
    try:
        path.chmod(mode)
    except OSError:
        pass


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "certs")
    out.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "webhook-platform-internal-ca")])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    _write_pem(out / "ca.crt", ca_cert.public_bytes(serialization.Encoding.PEM), 0o644)
    _write_pem(
        out / "ca.key",
        ca_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
        0o600,
    )

    for service, sans in SERVICES:
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, service)])
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(ca_name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=365))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(_san(sans), critical=False)
            .sign(ca_key, hashes.SHA256())
        )
        _write_pem(out / f"{service}.crt", cert.public_bytes(serialization.Encoding.PEM), 0o644)
        _write_pem(
            out / f"{service}.key",
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ),
            0o600,
        )
    print(f"Generated internal CA and {len(SERVICES)} service mTLS certs in {out}")


if __name__ == "__main__":
    main()
