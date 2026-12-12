"""Endpoint signing secrets (FR-SEC-01, NFR-SEC-04, DB-18).

A secret is 32 random bytes, shown as `whsec_` plus their standard Base64. It is stored
sealed: AES-256-GCM under a data key that the key provider wraps.
"""

import base64
from dataclasses import dataclass
from datetime import datetime

SECRET_BYTES = 32
PREFIX = "whsec_"


@dataclass(frozen=True)
class SealedSecret:
    ciphertext: bytes  # includes the 16-byte GCM tag
    nonce: bytes  # 12 random bytes, new for every encryption
    wrapped_data_key: bytes
    data_key_id: str  # the master key that wrapped the data key


@dataclass(frozen=True)
class SecretVersion:
    version: int
    scheme: str  # v1 (HMAC); v2a (ed25519) comes in V1.1
    sealed: SealedSecret
    valid_from: datetime
    valid_until: datetime | None


@dataclass(frozen=True)
class SigningVersion:
    """What an endpoint representation shows of a secret: never the secret (C.8.7)."""

    version: int
    scheme: str
    valid_until: datetime | None


def context(tenant_id: str, endpoint_id: str, version: int) -> bytes:
    """Associated data binding a ciphertext to its row, so it cannot be moved (NFR-SEC-04)."""
    return f"{tenant_id}/{endpoint_id}/{version}".encode()


def format_secret(secret: bytes) -> str:
    return PREFIX + base64.b64encode(secret).decode()
