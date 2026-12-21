"""NFR-SEC-04, FR-SEC-06: envelope encryption under the local master-key file."""

import base64
import os
from pathlib import Path

import pytest

from webhooks.core.errors import SecretCorruptError, SecretUnsealError
from webhooks.domain.secrets import SealedSecret
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.key_provider.local import LocalKeyProvider

SECRET = os.urandom(32)
CONTEXT = b"ten_1/ep_1/1"


def _cipher() -> EnvelopeCipher:
    return EnvelopeCipher(LocalKeyProvider(os.urandom(32)))


async def test_round_trip_never_stores_the_plaintext() -> None:
    cipher = _cipher()
    sealed = await cipher.seal(SECRET, CONTEXT)
    assert len(sealed.nonce) == 12
    assert SECRET not in sealed.ciphertext + sealed.wrapped_data_key
    assert sealed.data_key_id.startswith("local:")
    assert await cipher.open(sealed, CONTEXT) == SECRET


async def test_each_seal_uses_a_new_data_key_and_nonce() -> None:
    cipher = _cipher()
    one, two = await cipher.seal(SECRET, CONTEXT), await cipher.seal(SECRET, CONTEXT)
    assert one.nonce != two.nonce
    assert one.wrapped_data_key != two.wrapped_data_key
    assert one.ciphertext != two.ciphertext


async def test_another_context_or_a_changed_byte_fails() -> None:
    cipher = _cipher()
    sealed = await cipher.seal(SECRET, CONTEXT)
    with pytest.raises(SecretCorruptError):  # copied to another endpoint or version
        await cipher.open(sealed, b"ten_1/ep_2/1")
    flipped = bytes([sealed.ciphertext[0] ^ 1]) + sealed.ciphertext[1:]
    with pytest.raises(SecretCorruptError):
        await cipher.open(
            SealedSecret(flipped, sealed.nonce, sealed.wrapped_data_key, sealed.data_key_id),
            CONTEXT,
        )


async def test_a_damaged_wrapped_data_key_is_corrupt_not_unloaded() -> None:
    """P1-02: a changed wrapped key is permanent damage (dead-letter), not a missing master key."""
    cipher = _cipher()
    sealed = await cipher.seal(SECRET, CONTEXT)
    wrapped = bytes([sealed.wrapped_data_key[0] ^ 1]) + sealed.wrapped_data_key[1:]
    with pytest.raises(SecretCorruptError):
        await cipher.open(
            SealedSecret(sealed.ciphertext, sealed.nonce, wrapped, sealed.data_key_id), CONTEXT
        )


async def test_another_master_key_cannot_open_it() -> None:
    sealed = await _cipher().seal(SECRET, CONTEXT)
    with pytest.raises(SecretUnsealError, match="not loaded"):
        await _cipher().open(sealed, CONTEXT)


def test_key_file_holds_base64_of_32_bytes(tmp_path: Path) -> None:
    key = os.urandom(32)
    path = tmp_path / "master.key"
    path.write_text(base64.b64encode(key).decode() + "\n")
    assert LocalKeyProvider.from_file(str(path)).key_id == LocalKeyProvider(key).key_id
    path.write_text(base64.b64encode(os.urandom(16)).decode())
    with pytest.raises(ValueError, match="32 bytes"):
        LocalKeyProvider.from_file(str(path))
