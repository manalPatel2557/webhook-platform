"""Envelope encryption of secrets (NFR-SEC-04, ADR-0004).

Each secret gets its own random 256-bit data key and 96-bit nonce. AES-256-GCM encrypts it
with the caller's context as associated data, so a ciphertext copied to another row fails to
decrypt. The key provider wraps the data key; only the wrapped form is stored.
"""

import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from webhooks.domain.ports import KeyProvider
from webhooks.domain.secrets import SealedSecret


class EnvelopeCipher:
    def __init__(self, provider: KeyProvider) -> None:
        self._provider = provider

    async def seal(self, plaintext: bytes, context: bytes) -> SealedSecret:
        data_key = AESGCM.generate_key(bit_length=256)
        nonce = os.urandom(12)
        ciphertext = AESGCM(data_key).encrypt(nonce, plaintext, context)
        wrapped = await self._provider.wrap(data_key)
        return SealedSecret(ciphertext, nonce, wrapped, self._provider.key_id)

    async def open(self, sealed: SealedSecret, context: bytes) -> bytes:
        """Raises cryptography's InvalidTag if the ciphertext or context was changed."""
        data_key = await self._provider.unwrap(sealed.wrapped_data_key, sealed.data_key_id)
        return AESGCM(data_key).decrypt(sealed.nonce, sealed.ciphertext, context)
