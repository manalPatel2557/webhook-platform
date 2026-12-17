"""FR-SEC-08: verify `mldsa65` fixtures independently from the FIPS 204 spec."""

import base64
import hashlib
import json
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PublicKey


def _check(case: dict[str, object]) -> bool:
    headers = case["headers"]
    assert isinstance(headers, dict)
    pub_raw = base64.b64decode(str(case["public_key"])[5:])
    key = MLDSA65PublicKey.from_public_bytes(pub_raw)
    msg = (
        f"{case['endpoint_id']}.{headers['webhook-id']}.{headers['webhook-timestamp']}.".encode()
        + str(case["body"]).encode()
    )
    digest = hashlib.sha256(msg).digest()
    for part in str(headers["webhook-signature"]).split():
        scheme, _, value = part.partition(",")
        if scheme != "mldsa65":
            continue
        try:
            key.verify(base64.b64decode(value), digest)
            return True
        except (InvalidSignature, ValueError):
            continue
    return False


def main() -> None:
    cases = json.loads(Path(sys.argv[1]).read_text())
    failed = 0
    for case in cases:
        ok = _check(case)
        passed = ok == case["valid"]
        failed += 0 if passed else 1
        print(f"{'PASS' if passed else 'FAIL'} py-mldsa65: {case['name']} (verified={ok})")
    sys.exit(1 if failed or not cases else 0)


if __name__ == "__main__":
    main()
