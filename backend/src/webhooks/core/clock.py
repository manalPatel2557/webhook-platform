"""Injectable clock (design C.3, `Clock` port).

Code that needs the time asks a Clock instead of calling datetime.now() itself, so tests
can freeze or move time (for example to walk a job through a 3-day retry schedule).
"""

from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """Return the current time as a timezone-aware UTC datetime (DR-03)."""
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)
