#!/usr/bin/env python3
"""Internal ECDSA P-256 CA and mutual-TLS certificates (NFR-SEC-08, ADR-0029).

Usage:
    python scripts/gen-mtls-certs.py [output-dir]
Writes ca/ca.crt and ca/ca.key, and one folder per service with ca.crt, tls.crt and tls.key, so a
service can be given its own folder only. Run as root (the `certs` service of
docker-compose.split.yml), each key belongs to the user its service runs as and is readable by no
one else; run as another user, the files belong to that user.

Safe to run again: it only replaces what is missing, close to expiry or signed by an older CA.
"""

import ipaddress
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

CA_LIFE, LEAF_LIFE, RENEW_BEFORE = timedelta(days=1825), timedelta(days=365), timedelta(days=30)
_APP = (65532, 65532)  # backend/Dockerfile
_CADDY = (1000, 1000)  # `user:` of the caddy services

# name -> (host names and addresses, (uid, gid) the service runs as)
SERVICES: dict[str, tuple[list[str], tuple[int, int]]] = {
    "postgres": (["postgres", "localhost", "127.0.0.1"], (70, 70)),  # postgres:16-alpine
    "valkey": (["valkey", "localhost", "127.0.0.1"], (999, 1000)),
    "kafka": (["kafka", "localhost"], (1000, 1000)),  # apache/kafka, --profile kafka
    "migrate": (["migrate"], _APP),  # also the partitions service: both connect as webhook_owner
    "ingestion-api": (["ingestion-api", "localhost"], _APP),
    "management-api": (["management-api", "localhost"], _APP),
    "worker": (["worker", "localhost"], _APP),
    "egress-proxy": (["egress-proxy", "localhost", "127.0.0.1"], _APP),
    "backup": (["backup"], (70, 70)),  # infra/backup/Dockerfile, --profile backup
    "dashboard": (["dashboard"], _CADDY),  # its mTLS sidecar
    "caddy": (["caddy", "localhost"], _CADDY),
}


def _san(hosts: list[str]) -> x509.SubjectAlternativeName:
    names: list[x509.GeneralName] = []
    for h in hosts:
        try:
            names.append(x509.IPAddress(ipaddress.ip_address(h)))
        except ValueError:
            names.append(x509.DNSName(h))
    return x509.SubjectAlternativeName(names)


def _put(path: Path, data: bytes, mode: int, owner: tuple[int, int] | None = None) -> None:
    """Replaces the file; it never exists with a wider mode than `mode`."""
    path.unlink(missing_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "wb") as f:
        f.write(data)
    if owner and hasattr(os, "geteuid") and os.geteuid() == 0:
        os.chown(path, *owner)


def _key_pem(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def _current(cert_file: Path, key_file: Path, now: datetime) -> x509.Certificate | None:
    """The certificate, if it and its key exist and it is not close to expiry."""
    if not (cert_file.is_file() and key_file.is_file()):
        return None
    cert = x509.load_pem_x509_certificate(cert_file.read_bytes())
    return cert if cert.not_valid_after_utc - now > RENEW_BEFORE else None


def _builder(
    name: x509.Name, issuer: x509.Name, key: ec.EllipticCurvePrivateKey, now: datetime
) -> x509.CertificateBuilder:
    return (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
    )


def _ca(folder: Path, now: datetime) -> tuple[x509.Certificate, ec.EllipticCurvePrivateKey]:
    cert_file, key_file = folder / "ca.crt", folder / "ca.key"
    cert = _current(cert_file, key_file, now)
    if cert is not None:
        key = serialization.load_pem_private_key(key_file.read_bytes(), password=None)
        assert isinstance(key, ec.EllipticCurvePrivateKey)
        return cert, key
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "webhook-platform-internal-ca")])
    usage = dict.fromkeys(
        ("digital_signature", "content_commitment", "key_encipherment", "data_encipherment",
         "key_agreement", "encipher_only", "decipher_only"), False)  # fmt: skip
    cert = (
        _builder(name, name, key, now)
        .not_valid_after(now + CA_LIFE)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.KeyUsage(key_cert_sign=True, crl_sign=True, **usage), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_file.unlink(missing_ok=True)  # an interrupted run leaves no pair that does not match
    _put(key_file, _key_pem(key), 0o600)
    _put(cert_file, cert.public_bytes(serialization.Encoding.PEM), 0o644)
    return cert, key


def _issued_by(cert: x509.Certificate, ca: x509.Certificate) -> bool:
    try:
        cert.verify_directly_issued_by(ca)
    except (ValueError, TypeError, InvalidSignature):
        return False
    return True


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "certs")
    now = datetime.now(UTC)
    for name in ("ca", *SERVICES):
        (out / name).mkdir(parents=True, exist_ok=True)
    ca_cert, ca_key = _ca(out / "ca", now)
    ca_pem = ca_cert.public_bytes(serialization.Encoding.PEM)

    issued = []
    for service, (hosts, owner) in SERVICES.items():
        cert_file, key_file = out / service / "tls.crt", out / service / "tls.key"
        cert = _current(cert_file, key_file, now)
        if cert is not None and _issued_by(cert, ca_cert):
            continue
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, service)])
        cert = (
            _builder(name, ca_cert.subject, key, now)
            .not_valid_after(min(now + LEAF_LIFE, ca_cert.not_valid_after_utc))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                critical=False,
            )
            .add_extension(_san(hosts), critical=False)
            .sign(ca_key, hashes.SHA256())
        )
        cert_file.unlink(missing_ok=True)
        _put(key_file, _key_pem(key), 0o400, owner)
        if service == "kafka":  # Kafka reads a PEM key and certificate from one file only
            both = _key_pem(key) + cert.public_bytes(serialization.Encoding.PEM)
            _put(out / service / "keystore.pem", both, 0o400, owner)
        _put(out / service / "ca.crt", ca_pem, 0o644)
        _put(cert_file, cert.public_bytes(serialization.Encoding.PEM), 0o644)
        issued.append(service)
    print(f"mTLS certificates in {out}: issued {', '.join(issued) or 'none, all are current'}")


if __name__ == "__main__":
    main()
