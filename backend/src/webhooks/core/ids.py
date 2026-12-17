"""Prefixed ULID identifiers (DB-01, DR-02).

An ID is a prefix, an underscore and a 26-character ULID in Crockford base32, for example
`msg_01JEZ3K8X6Q0V9W2B4C5D7E8F9`. The first 10 characters encode the creation time in
milliseconds, so IDs sort by age; the other 16 are 80 random bits, so they cannot be guessed.
The alphabet has no `.`, which Standard Webhooks forbids in `webhook-id`.
"""

import secrets
import time
from typing import Literal

Prefix = Literal[
    "app",
    "ep",
    "msg",
    "job",
    "att",
    "key",
    "usr",
    "ten",
    "req",
    "inv",
    "rpl",
    "pl",
    "ps",
    "fam",
    "pkc",
    "inb",
]  # req: C.8.1; inv, rpl, pl, ps, fam: V1.1; pkc: passkey challenges; inb: inbound sources

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # no I, L, O, U


def new_id(prefix: Prefix) -> str:
    value = (time.time_ns() // 1_000_000) << 80 | secrets.randbits(80)  # 48-bit ms + 80 random
    chars = [_CROCKFORD[(value >> shift) & 31] for shift in range(125, -1, -5)]
    return f"{prefix}_{''.join(chars)}"


def id_time(value: str) -> float:
    """Seconds since the epoch when the ID was made: its first 10 ULID characters (DB-01)."""
    ulid = value.split("_", 1)[1]
    number = 0
    for char in ulid:
        number = number * 32 + _CROCKFORD.index(char)
    return (number >> 80) / 1000
