"""Standard Webhooks `v1` signatures (FR-DEL-01, FR-SEC-04).

Signed content: `{webhook-id}.{webhook-timestamp}.` followed by the exact body bytes.
Each signature is `v1,` + standard Base64 of HMAC-SHA256 keyed with the raw 32-byte secret
(the bytes behind `whsec_`). During a rotation an endpoint has several active secrets, so the
header carries one signature per secret, separated by single spaces. `v2a` arrives in V1.1.
"""

import base64
import hashlib
import hmac
from collections.abc import Sequence


def signature_header(msg_id: str, timestamp: int, body: bytes, keys: Sequence[bytes]) -> str:
    if not keys:
        raise ValueError("an endpoint needs at least one active secret to sign")
    signed = f"{msg_id}.{timestamp}.".encode() + body
    return " ".join(
        "v1," + base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
        for key in keys
    )
