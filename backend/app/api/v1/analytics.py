from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text

from app.analytics.sales import IST, Filters, data_range, sales_report
from app.core.auth import CurrentUser
from app.core.database import user_session

router = APIRouter(prefix="/api/v1", tags=["Analytics"])

MAX_DAYS = 3 * 366
# Quick periods, counted back from the last day that has data.
PERIOD_DAYS = {"30d": 30, "90d": 90, "12m": 365, "all": MAX_DAYS}


@router.get("/analytics/sales")
def sales(
    user: CurrentUser,
    organization_id: UUID,
    start: date | None = None,
    end: date | None = None,
    marketplace: Annotated[str | None, Query(pattern=r"^[a-z_]{2,30}$")] = None,
    period: Literal["30d", "90d", "12m", "all"] | None = None,
) -> dict:
    """Sales numbers for one business and period. Dates are in IST and both are included.

    Give either start and end dates, or a quick period counted back from the
    last day that has data. With neither, the period is the last 90 days with data.
    """
    if period and (start or end):
        raise HTTPException(status_code=400, detail="Give either dates or a quick period, not both.")
    if (start is None) != (end is None):
        raise HTTPException(status_code=400, detail="Give both a start and an end date, or neither.")
    if start and end and end < start:
        raise HTTPException(status_code=400, detail="The end date is before the start date.")
    if start and end and (end - start).days + 1 > MAX_DAYS:
        raise HTTPException(status_code=400, detail="Choose a period of 3 years or less.")

    with user_session(user.id) as session:
        member = session.execute(
            text("select app.is_member(:org)"), {"org": organization_id}
        ).scalar_one()
        if not member:
            raise HTTPException(status_code=404, detail="Business not found.")
        is_demo = session.execute(
            text("select exists (select 1 from app.products "
                 "where organization_id = :org and data_source = 'synthetic')"),
            {"org": organization_id},
        ).scalar_one()
        found = data_range(session, organization_id)
        if start is None or end is None:
            end = found[1] if found else datetime.now(IST).date()
            start = end - timedelta(days=PERIOD_DAYS[period or "90d"] - 1)
            if period == "all" and found:
                start = max(start, found[0])
        report = sales_report(session, Filters(organization_id, start, end, marketplace),
                              as_of=found[1] if found else None)

    return {
        "is_demo": is_demo,
        "data_range": {"first_day": found[0].isoformat(), "last_day": found[1].isoformat()} if found else None,
        "period": {"start": start.isoformat(), "end": end.isoformat(), "quick": period},
        "marketplace": marketplace,
        **report,
    }
