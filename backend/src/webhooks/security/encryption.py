"""Envelope encryption of secrets (NFR-SEC-04, ADR-0004).

Each secret gets its own random 256-bit data key and 96-bit nonce. AES-256-GCM encrypts it
with the caller's context as associated data, so a ciphertext copied to another row fails to
decrypt. The key provider wraps the data key; only the wrapped form is stored.
"""

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.keywrap import InvalidUnwrap

from webhooks.core.errors import SecretCorruptError, SecretUnsealError
from webhooks.domain.ports import KeyProvider
from webhooks.domain.secrets import SealedSecret


class EnvelopeCipher:
    def __init__(self, provider: KeyProvider) -> None:
        self._provider = provider

    def has_cached_key(self) -> bool:
        checker = getattr(self._provider, "has_cached_keys", None)
        return bool(checker()) if callable(checker) else False

    async def seal(self, plaintext: bytes, context: bytes) -> SealedSecret:
        data_key = AESGCM.generate_key(bit_length=256)
        nonce = os.urandom(12)
        ciphertext = AESGCM(data_key).encrypt(nonce, plaintext, context)
        wrapped = await self._provider.wrap(data_key)
        return SealedSecret(ciphertext, nonce, wrapped, self._provider.key_id)

    async def open(self, sealed: SealedSecret, context: bytes) -> bytes:
        """Raises SecretCorruptError if the ciphertext or context was changed, or
        SecretUnsealError if the wrapping master key is not loaded."""
        try:
            data_key = await self._provider.unwrap(sealed.wrapped_data_key, sealed.data_key_id)
        except ValueError as exc:
            # fixed text: the cause names the key id, which an API error must not echo
            raise SecretUnsealError("Master key not loaded.") from exc
        except InvalidUnwrap as exc:  # the stored wrapped key itself was damaged
            raise SecretCorruptError("sealed value failed its integrity check") from exc
        try:
            return AESGCM(data_key).decrypt(sealed.nonce, sealed.ciphertext, context)
        except InvalidTag as exc:  # services never import cryptography, so translate it here
            raise SecretCorruptError("sealed value failed its integrity check") from exc
