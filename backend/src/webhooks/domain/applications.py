"""Applications (FR-APP-01): a tenant's customer, addressed by ID or by its own external ID."""

from dataclasses import dataclass
from datetime import datetime

APP_PREFIX = "app_"  # external IDs may not start with it, so `{app}` in a path is unambiguous


@dataclass(frozen=True)
class Application:
    id: str
    name: str
    external_id: str | None
    created_at: datetime
    updated_at: datetime
