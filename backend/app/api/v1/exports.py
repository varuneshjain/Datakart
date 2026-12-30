"""Download what a page shows as CSV, Excel or PDF.

Each export calls the same report code as its page, with the same filters, so the file matches
the screen. Owners, admins and analysts can export; viewers can only read.
"""

from datetime import date, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import text

from app.analytics.customers import segment_report
from app.analytics.pricing import pricing_report
from app.analytics.products import DEFAULT_WEIGHTS, product_report
from app.analytics.sales import data_range
from app.api.v1.analytics import Marketplace, QuickPeriod, Weight, product_forecast_report, run_report
from app.api.v1.recommendations import recommendation_report
from app.core.auth import CurrentUser
from app.exports.tables import BUILDERS
from app.exports.writers import WRITERS
from app.ml import inventory, product_forecast

router = APIRouter(prefix="/api/v1", tags=["Exports"])

EXPORTERS = ["owner", "admin", "analyst"]
Report = Literal["products", "pricing", "stock", "customers", "advice"]
Format = Literal["csv", "xlsx", "pdf"]


@router.get("/exports/{report}")
def export(
    user: CurrentUser,
    report: Report,
    organization_id: UUID,
    format: Format = "csv",
    start: date | None = None,
    end: date | None = None,
    marketplace: Marketplace = None,
    period: QuickPeriod = None,
    weight_net_sales: Weight = DEFAULT_WEIGHTS["net_sales"],
    weight_gross_margin: Weight = DEFAULT_WEIGHTS["gross_margin"],
    weight_growth: Weight = DEFAULT_WEIGHTS["growth"],
    weight_return_rate: Weight = DEFAULT_WEIGHTS["return_rate"],
    lead_time_days: Annotated[float | None, Query(ge=1, le=180)] = None,
    lead_time_sd_days: Annotated[float | None, Query(ge=0, le=60)] = None,
    service_level: Annotated[float | None, Query(ge=80, le=99.9)] = None,
    overstock_days: Annotated[int | None, Query(ge=30, le=365)] = None,
) -> Response:
    """The page's table as a file. Filters are the page's own: period and marketplace, score weights
    (products) and stock settings (stock; saved settings unless given). Customers use the year up to `end`; stock and advice use the
    latest data."""
    weights = {"net_sales": weight_net_sales, "gross_margin": weight_gross_margin,
               "growth": weight_growth, "return_rate": weight_return_rate}
    if report == "products" and sum(weights.values()) == 0:
        raise HTTPException(status_code=400, detail="Give at least one score weight above 0.")

    def build(session, filters, last_day):
        allowed = session.execute(text("select app.has_role(:org, :roles)"),
                                  {"org": organization_id, "roles": EXPORTERS}).scalar_one()
        if not allowed:
            raise HTTPException(status_code=403, detail="Viewers can see reports but cannot export them.")
        name = session.execute(text("select name from app.organizations where id = :org"),
                               {"org": organization_id}).scalar_one()
        if report == "products":
            data = product_report(session, filters, weights)
        elif report == "pricing":
            data = pricing_report(session, filters, last_day)
        elif report == "customers":
            span = data_range(session, organization_id)
            data = segment_report(session, filters, (span or (None,))[0])
        elif report == "advice":
            data = recommendation_report(session, organization_id, filters, last_day)
            if data["recommendations"] is None:
                raise HTTPException(status_code=404, detail="There is no advice to export yet.")
        else:
            found = data_range(session, organization_id)
            loaded = product_forecast.load(session, organization_id)
            forecast = product_forecast_report(session, organization_id, loaded)["forecast"]
            if not found or forecast is None:
                raise HTTPException(status_code=404, detail="There is no stock plan to export yet.")
            settings, note = inventory.choose_settings(
                session, organization_id, lead_time_days=lead_time_days, lead_time_sd_days=lead_time_sd_days,
                service_level=service_level, overstock_days=overstock_days)
            data = {"inventory": inventory.plan(forecast, loaded, inventory.load_stock(session, organization_id),
                                                found[1], settings, note)}
        return {"business": name, "export": data}

    if report == "customers":
        start = end - timedelta(days=364) if end else None
        period = None
    if report in ("stock", "advice"):
        start, end, marketplace, period = None, None, None, "90d"
    result = run_report(user, organization_id, start, end, marketplace, period, build)

    table = BUILDERS[report](result["export"])
    window = result["period"]
    if report in ("stock", "advice"):
        when = f"Latest data, up to {result['data_range']['last_day']}" if result.get("data_range") else "Latest data"
    elif report == "customers":
        when = f"The year up to {window['end']}"
    else:
        when = f"{window['start']} to {window['end']}"
    where = f", {result['marketplace']} only" if result.get("marketplace") else ", all marketplaces"
    writer, media_type = WRITERS[format]
    body = writer(table, result["business"], when + where, bool(result["is_demo"]))
    suffix = "-synthetic-demo-data" if result["is_demo"] else ""
    filename = f"datakart-{report}-{window['end']}{suffix}.{format}"
    return Response(body, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"',
                             "Cache-Control": "no-store"})
