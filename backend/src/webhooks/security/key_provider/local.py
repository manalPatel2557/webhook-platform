"""The V1.0 key provider: a master key read from a local file (FR-SEC-06, ADR-0004).

The file holds the standard Base64 of 32 random bytes. It lives outside the database and is
backed up separately (DR-14): losing it loses every stored secret.
"""

import base64
import hashlib
from pathlib import Path

from cryptography.hazmat.primitives.keywrap import aes_key_unwrap, aes_key_wrap


class LocalKeyProvider:
    def __init__(self, master_key: bytes) -> None:
        if len(master_key) != 32:
            raise ValueError("The master key must be 32 bytes.")
        self._key = master_key
        # names the key without revealing it, so a later master key can sit beside this one
        self.key_id = "local:" + hashlib.sha256(master_key).hexdigest()[:16]

    @classmethod
    def from_file(cls, path: str) -> "LocalKeyProvider":
        return cls(base64.b64decode(Path(path).read_text().strip(), validate=True))

    # shortcut: no unwrapped-key cache, as unwrapping here is local; add it with OpenBao (V1.1)
    async def wrap(self, data_key: bytes) -> bytes:
        return aes_key_wrap(self._key, data_key)  # RFC 3394

    async def unwrap(self, wrapped: bytes, key_id: str) -> bytes:
        if key_id != self.key_id:
            raise ValueError(f"Data key was wrapped by master key {key_id}, which is not loaded.")
        return aes_key_unwrap(self._key, wrapped)
