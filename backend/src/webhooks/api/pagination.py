"""Signed list cursors (FR-API-02, design C.8.4).

A cursor is `<payload>.<tag>`, both base64url. The payload holds the position (created_at and
ID of the last row shown), what the list was (route, filters and sort, hashed), and when it
was issued. The tag is HMAC-SHA256 of the payload under the server's cursor key, so a client
cannot forge or edit a cursor; it can only hand back one the server gave it.
"""

import base64
import binascii
import hashlib
import hmac
import json
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Annotated, TypeVar

from fastapi import Query

from webhooks.core.clock import Clock
from webhooks.core.errors import CursorMismatchError, InvalidCursorError
from webhooks.domain.ports import After

LIFETIME = timedelta(hours=24)

Limit = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[str | None, Query(max_length=1000)]

Row = TypeVar("Row")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _binding(listing: str) -> str:
    return hashlib.sha256(listing.encode()).hexdigest()[:32]


class Cursors:
    def __init__(self, key: bytes, clock: Clock) -> None:
        self._key = key
        self._clock = clock

    def encode(self, position: tuple[datetime, str], listing: str) -> str:
        payload = json.dumps(
            {
                "v": 1,
                "at": position[0].isoformat(),  # full microseconds: positions must be exact
                "id": position[1],
                "b": _binding(listing),
                "iat": int(self._clock.now().timestamp()),
            },
            separators=(",", ":"),
        ).encode()
        return _b64(payload) + "." + _b64(self._tag(payload))

    def decode(self, cursor: str | None, listing: str) -> After:
        """The position a cursor continues from; None for the first page."""
        if cursor is None:
            return None
        try:
            payload_text, tag_text = cursor.split(".")
            payload, tag = _unb64(payload_text), _unb64(tag_text)
        except (ValueError, binascii.Error) as exc:
            raise InvalidCursorError("Cursor is malformed.") from exc
        if not hmac.compare_digest(tag, self._tag(payload)):
            raise InvalidCursorError("Cursor is not one this server issued.")
        data = json.loads(payload)  # signed by us, so well-formed
        issued = datetime.fromtimestamp(data["iat"], UTC)
        if self._clock.now() - issued > LIFETIME:
            raise InvalidCursorError("Cursor expired; start again from the first page.")
        if data["b"] != _binding(listing):
            raise CursorMismatchError("Cursor belongs to a list with other filters or sort.")
        return datetime.fromisoformat(data["at"]), data["id"]

    def page(
        self,
        rows: Sequence[Row],
        limit: int,
        listing: str,
        position: Callable[[Row], tuple[datetime, str]],
    ) -> tuple[Sequence[Row], str | None]:
        """Rows were fetched with limit + 1: the extra row only says another page exists."""
        if len(rows) <= limit:
            return rows, None
        return rows[:limit], self.encode(position(rows[limit - 1]), listing)

    def _tag(self, payload: bytes) -> bytes:
        return hmac.new(self._key, payload, hashlib.sha256).digest()
