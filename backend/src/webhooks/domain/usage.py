"""Daily usage metering and tenant plans (FR-BIL-01 to FR-BIL-03)."""

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class DailyUsage:
    usage_date: date
    messages_accepted: int
    delivery_attempts: int
    bytes_delivered: int


@dataclass(frozen=True)
class UsageReport:
    plan: str
    monthly_message_limit: int | None
    application_limit: int | None
    endpoint_limit: int | None
    days: list[DailyUsage]


def utc_month_bounds(now: datetime) -> tuple[date, date]:
    """Inclusive [first day of UTC month, current UTC day] for monthly plan checks."""
    today = now.date()
    return today.replace(day=1), today
