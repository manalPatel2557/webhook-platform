"""Endpoint signing secrets (FR-SEC-01, NFR-SEC-04, DB-18).

A secret is 32 random bytes, shown as `whsec_` plus their standard Base64. It is stored
sealed: AES-256-GCM under a data key that the key provider wraps.
"""

import base64
from dataclasses import dataclass
from datetime import datetime, timedelta

SECRET_BYTES = 32
PREFIX = "whsec_"
PUBLIC_PREFIX = "whpk_"  # v2a / mldsa65 public key (FR-SEC-07, FR-SEC-08)
SCHEMES = ("v1", "v2a", "mldsa65")
ROTATION_OVERLAP = timedelta(hours=24)  # FR-SEC-02


@dataclass(frozen=True)
class SealedSecret:
    ciphertext: bytes  # includes the 16-byte GCM tag
    nonce: bytes  # 12 random bytes, new for every encryption
    wrapped_data_key: bytes
    data_key_id: str  # the master key that wrapped the data key


@dataclass(frozen=True)
class SecretVersion:
    version: int
    scheme: str  # v1: sealed HMAC secret; v2a: sealed ed25519 private seed
    sealed: SealedSecret
    valid_from: datetime
    valid_until: datetime | None
    public_key: bytes | None = None  # v2a only


@dataclass(frozen=True)
class SigningVersion:
    """What an endpoint representation shows of a secret: never the secret (C.8.7)."""

    version: int
    scheme: str
    valid_until: datetime | None


def context(tenant_id: str, endpoint_id: str, version: int) -> bytes:
    """Associated data binding a ciphertext to its row, so it cannot be moved (NFR-SEC-04)."""
    return f"{tenant_id}/{endpoint_id}/{version}".encode()


def headers_context(tenant_id: str, endpoint_id: str) -> bytes:
    """Associated data of an endpoint's sealed custom headers (FR-END-08)."""
    return f"{tenant_id}/{endpoint_id}/headers".encode()


def body_context(tenant_id: str, message_id: str) -> bytes:
    """Associated data of a sealed message body (FR-SEC-05)."""
    return f"{tenant_id}/{message_id}/body".encode()


def inbound_context(tenant_id: str, source_id: str) -> bytes:
    """Associated data of an inbound source's sealed verification secret (FR-INB-02)."""
    return f"{tenant_id}/{source_id}/inbound".encode()


def destination_context(tenant_id: str, endpoint_id: str) -> bytes:
    """Associated data of an S3/Kafka endpoint's sealed destination credentials."""
    return f"{tenant_id}/{endpoint_id}/destination".encode()


def archive_context(tenant_id: str, archive_date: str) -> bytes:
    """Associated data of an encrypted S3 retention archive object (FR-OPS-09)."""
    return f"{tenant_id}/{archive_date}/archive".encode()


def format_secret(secret: bytes) -> str:
    return PREFIX + base64.b64encode(secret).decode()


def format_public_key(public_key: bytes) -> str:
    return PUBLIC_PREFIX + base64.b64encode(public_key).decode()
