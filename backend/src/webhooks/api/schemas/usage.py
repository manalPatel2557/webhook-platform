"""Usage metering and plan limits (FR-BIL-01 to FR-BIL-03)."""

from datetime import date

from pydantic import BaseModel


class PlanLimitsOut(BaseModel):
    monthly_messages: int | None
    applications: int | None
    endpoints: int | None


class UsageTotalsOut(BaseModel):
    messages_accepted: int
    delivery_attempts: int
    bytes_delivered: int


class DailyUsageOut(BaseModel):
    date: date
    messages_accepted: int
    delivery_attempts: int
    bytes_delivered: int


class UsageReportOut(BaseModel):
    plan: str
    limits: PlanLimitsOut
    totals: UsageTotalsOut
    data: list[DailyUsageOut]
