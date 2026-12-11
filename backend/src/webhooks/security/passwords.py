"""Argon2id password hashing (FR-AUTH-01).

argon2-cffi's defaults are Argon2id with the RFC 9106 low-memory parameters. The stored value
is a PHC string (`$argon2id$v=19$m=...`), which records its own parameters and salt.
"""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError


class Argon2PasswordHasher:
    def __init__(self) -> None:
        self._hasher = PasswordHasher()

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, password_hash: str, password: str) -> bool:
        try:
            return self._hasher.verify(password_hash, password)
        except (VerificationError, InvalidHashError):
            return False
