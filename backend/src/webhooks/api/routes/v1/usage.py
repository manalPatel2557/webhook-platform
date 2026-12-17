"""GET /v1/usage (FR-BIL-03): owners and admins read daily usage as JSON or CSV."""

import csv
import io
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response

from webhooks.api.dependencies import tenant_member
from webhooks.api.schemas.usage import (
    DailyUsageOut,
    PlanLimitsOut,
    UsageReportOut,
    UsageTotalsOut,
)
from webhooks.domain.accounts import TenantMember
from webhooks.services.usage import UsageService

router = APIRouter(prefix="/v1/usage", tags=["usage"])


def _service(request: Request) -> UsageService:
    service: UsageService = request.app.state.usage
    return service


@router.get(
    "",
    response_model=UsageReportOut,
    responses={200: {"content": {"application/json": {}, "text/csv": {}}}},
)
async def get_usage(
    request: Request,
    who: Annotated[TenantMember, Depends(tenant_member)],
    service: Annotated[UsageService, Depends(_service)],
    since: date | None = None,
    until: date | None = None,
    format: Literal["json", "csv"] | None = None,
) -> Response | UsageReportOut:
    """Daily usage for a UTC date range (default: last 30 days). Owners and admins only."""
    report = await service.report(who, since, until)
    wants_csv = format == "csv" or (
        format is None and "text/csv" in request.headers.get("accept", "").lower()
    )
    if wants_csv:
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\r\n")
        writer.writerow(["date", "messages_accepted", "delivery_attempts", "bytes_delivered"])
        for day in report.days:
            writer.writerow(
                [
                    day.usage_date.isoformat(),
                    day.messages_accepted,
                    day.delivery_attempts,
                    day.bytes_delivered,
                ]
            )
        return Response(
            buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="usage.csv"'},
        )
    return UsageReportOut(
        plan=report.plan,
        limits=PlanLimitsOut(
            monthly_messages=report.monthly_message_limit,
            applications=report.application_limit,
            endpoints=report.endpoint_limit,
        ),
        totals=UsageTotalsOut(
            messages_accepted=sum(d.messages_accepted for d in report.days),
            delivery_attempts=sum(d.delivery_attempts for d in report.days),
            bytes_delivered=sum(d.bytes_delivered for d in report.days),
        ),
        data=[
            DailyUsageOut(
                date=d.usage_date,
                messages_accepted=d.messages_accepted,
                delivery_attempts=d.delivery_attempts,
                bytes_delivered=d.bytes_delivered,
            )
            for d in report.days
        ],
    )
