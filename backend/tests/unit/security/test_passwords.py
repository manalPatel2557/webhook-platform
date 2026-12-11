"""FR-AUTH-01: Argon2id password hashing."""

from webhooks.security.passwords import Argon2PasswordHasher

_HASHER = Argon2PasswordHasher()


def test_hash_is_argon2id_and_verifies() -> None:
    stored = _HASHER.hash("correct horse battery")
    assert stored.startswith("$argon2id$")
    assert "correct horse" not in stored
    assert _HASHER.verify(stored, "correct horse battery")


def test_wrong_password_and_garbage_hash_fail_quietly() -> None:
    stored = _HASHER.hash("correct horse battery")
    assert not _HASHER.verify(stored, "wrong horse battery")
    assert not _HASHER.verify("not a hash", "correct horse battery")


def test_same_password_gets_a_new_salt() -> None:
    assert _HASHER.hash("same password!") != _HASHER.hash("same password!")
