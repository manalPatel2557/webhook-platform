"""Event types (FR-APP-02, DB-02): registered names such as `invoice.paid`.

Messages may only use registered, unarchived types, so a typo like `invoice.piad` is refused
instead of silently matching `invoice.*` subscribers (checked at ingestion, M3 block 7).
"""

import re
from dataclasses import dataclass
from datetime import datetime

NAME = re.compile(r"[a-zA-Z0-9_]+(\.[a-zA-Z0-9_]+)*")  # same rule as the database CHECK


@dataclass(frozen=True)
class EventType:
    name: str
    description: str | None
    archived_at: datetime | None
    created_at: datetime
