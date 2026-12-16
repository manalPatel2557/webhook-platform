"""FR-SEC-07: verify `v2a` fixtures as a receiver would, written from the spec (C.8.8).

Signed content: `{endpoint id}.{webhook-id}.{webhook-timestamp}.` + raw body; its SHA-256 is
verified with pure ed25519 against the `whpk_` key. Needs only `cryptography`.
"""

import base64
import hashlib
import json
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def verify(case: dict) -> bool:
    h = case["headers"]
    key = Ed25519PublicKey.from_public_bytes(base64.b64decode(case["public_key"][5:]))
    content = f"{case['endpoint_id']}.{h['webhook-id']}.{h['webhook-timestamp']}.".encode()
    digest = hashlib.sha256(content + case["body"].encode()).digest()
    for sig in h["webhook-signature"].split(" "):
        scheme, _, value = sig.partition(",")
        if scheme != "v2a":
            continue
        try:
            key.verify(base64.b64decode(value), digest)
            return True
        except InvalidSignature:
            pass
    return False


cases = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
failed = 0
for case in cases:
    ok = verify(case)
    passed = ok == case["valid"]
    failed += not passed
    print(f"{'PASS' if passed else 'FAIL'} python-v2a: {case['name']} (verified={ok})")
sys.exit(1 if failed or not cases else 0)
