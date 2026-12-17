"""Standard Webhooks signatures: `v1` HMAC, `v2a` ed25519, and `mldsa65` FIPS 204 (FR-SEC-08).

`v1` signs `{webhook-id}.{webhook-timestamp}.` + body with HMAC-SHA256 keyed with the raw
32-byte secret (the bytes behind `whsec_`).
`v2a` signs the SHA-256 of `{endpoint id}.{webhook-id}.{webhook-timestamp}.` + body with pure
ed25519; `mldsa65` signs the same SHA-256 digest with FIPS 204 ML-DSA-65. Receivers verify
both asymmetric schemes with the `whpk_` public key.
During a rotation an endpoint has several active versions, so the header carries one signature
per version, separated by single spaces.
"""

import base64
import hashlib
import hmac
from collections.abc import Sequence

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def signature_header(
    msg_id: str,
    timestamp: int,
    body: bytes,
    keys: Sequence[bytes],
    *,
    ed25519_seeds: Sequence[bytes] = (),
    mldsa65_seeds: Sequence[bytes] = (),
    endpoint_id: str = "",
) -> str:
    if not keys and not ed25519_seeds and not mldsa65_seeds:
        raise ValueError("an endpoint needs at least one active secret to sign")
    signed = f"{msg_id}.{timestamp}.".encode() + body
    sigs = [
        "v1," + base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
        for key in keys
    ]
    if ed25519_seeds or mldsa65_seeds:
        digest = hashlib.sha256(f"{endpoint_id}.".encode() + signed).digest()
        sigs += [
            "v2a,"
            + base64.b64encode(Ed25519PrivateKey.from_private_bytes(seed).sign(digest)).decode()
            for seed in ed25519_seeds
        ]
        sigs += [
            "mldsa65,"
            + base64.b64encode(MLDSA65PrivateKey.from_seed_bytes(seed).sign(digest)).decode()
            for seed in mldsa65_seeds
        ]
    return " ".join(sigs)


def new_ed25519_key() -> tuple[bytes, bytes]:
    """A new `v2a` key pair: (32-byte private seed, 32-byte public key)."""
    private = Ed25519PrivateKey.generate()
    seed = private.private_bytes_raw()
    return seed, private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


def new_mldsa65_key() -> tuple[bytes, bytes]:
    """A new `mldsa65` key pair: (32-byte private seed, 1952-byte FIPS 204 public key)."""
    private = MLDSA65PrivateKey.generate()
    seed = private.private_bytes_raw()
    return seed, private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
