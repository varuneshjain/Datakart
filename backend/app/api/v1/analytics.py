import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

import pandas as pd
from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import text

from app.analytics.customers import segment_report
from app.analytics.pricing import pricing_report
from app.analytics.products import DEFAULT_WEIGHTS, category_report, product_detail, product_report
from app.analytics.sales import IST, RETURN_WINDOW_DAYS, Filters, data_range, sales_report
from app.core.auth import CurrentUser
from app.core.database import user_session
from app.ml import forecast, inventory, product_forecast
from app.ml.churn import cached, train_and_score
from app.ml.snapshots import build as build_snapshots
from app.ml.snapshots import load_activity

router = APIRouter(prefix="/api/v1", tags=["Analytics"])
logger = logging.getLogger("uvicorn.error")

MAX_DAYS = 3 * 366
# Quick periods, counted back from the last day that has data.
PERIOD_DAYS = {"30d": 30, "90d": 90, "12m": 365, "all": MAX_DAYS}

Marketplace = Annotated[str | None, Query(pattern=r"^[a-z_]{2,30}$")]
QuickPeriod = Literal["30d", "90d", "12m", "all"] | None
Weight = Annotated[int, Query(ge=0, le=100)]


def run_report(
    user,
    organization_id: UUID,
    start: date | None,
    end: date | None,
    marketplace: str | None,
    period: str | None,
    build: Callable,
) -> dict:
    """Check the period, check membership, then build one report.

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
        filters = Filters(organization_id, start, end, marketplace)
        report = build(session, filters, found[1] if found else None)

    previous = filters.previous()
    return {
        "is_demo": is_demo,
        "data_range": {"first_day": found[0].isoformat(), "last_day": found[1].isoformat()} if found else None,
        "period": {"start": start.isoformat(), "end": end.isoformat(), "quick": period},
        "previous_period": {"start": previous.start.isoformat(), "end": previous.end.isoformat()},
        "marketplace": marketplace,
        # Returns for orders near the last day of data can still arrive.
        "provisional": bool(found) and end > found[1] - timedelta(days=RETURN_WINDOW_DAYS),
        "return_window_days": RETURN_WINDOW_DAYS,
        **report,
    }


@router.get("/analytics/sales")
def sales(
    user: CurrentUser,
    organization_id: UUID,
    start: date | None = None,
    end: date | None = None,
    marketplace: Marketplace = None,
    period: QuickPeriod = None,
) -> dict:
    """Sales and profit numbers for one business and period. Dates are in IST and both are included."""
    return run_report(user, organization_id, start, end, marketplace, period,
                      lambda session, filters, as_of: sales_report(session, filters, as_of=as_of))


@router.get("/analytics/products")
def products(
    user: CurrentUser,
    organization_id: UUID,
    start: date | None = None,
    end: date | None = None,
    marketplace: Marketplace = None,
    period: QuickPeriod = None,
    weight_net_sales: Weight = DEFAULT_WEIGHTS["net_sales"],
    weight_gross_margin: Weight = DEFAULT_WEIGHTS["gross_margin"],
    weight_growth: Weight = DEFAULT_WEIGHTS["growth"],
    weight_return_rate: Weight = DEFAULT_WEIGHTS["return_rate"],
) -> dict:
    """Every product with its numbers, its score, and the four product lists."""
    weights = {"net_sales": weight_net_sales, "gross_margin": weight_gross_margin,
               "growth": weight_growth, "return_rate": weight_return_rate}
    if sum(weights.values()) == 0:
        raise HTTPException(status_code=400, detail="Give at least one score weight above 0.")
    return run_report(user, organization_id, start, end, marketplace, period,
                      lambda session, filters, as_of: product_report(session, filters, weights))


@router.get("/analytics/products/{style_code}")
def product(
    user: CurrentUser,
    organization_id: UUID,
    style_code: Annotated[str, Path(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")],
    start: date | None = None,
    end: date | None = None,
    marketplace: Marketplace = None,
    period: QuickPeriod = None,
    weight_net_sales: Weight = DEFAULT_WEIGHTS["net_sales"],
    weight_gross_margin: Weight = DEFAULT_WEIGHTS["gross_margin"],
    weight_growth: Weight = DEFAULT_WEIGHTS["growth"],
    weight_return_rate: Weight = DEFAULT_WEIGHTS["return_rate"],
) -> dict:
    """One product: its numbers against the period before, trend, marketplaces, sizes and colours, and score."""
    weights = {"net_sales": weight_net_sales, "gross_margin": weight_gross_margin,
               "growth": weight_growth, "return_rate": weight_return_rate}
    if sum(weights.values()) == 0:
        raise HTTPException(status_code=400, detail="Give at least one score weight above 0.")

    def build(session, filters, as_of):
        report = product_detail(session, replace(filters, style_code=style_code), weights)
        if report is None:
            raise HTTPException(status_code=404, detail="Product not found.")
        return report

    return run_report(user, organization_id, start, end, marketplace, period, build)


@router.get("/analytics/categories")
def categories(
    user: CurrentUser,
    organization_id: UUID,
    start: date | None = None,
    end: date | None = None,
    marketplace: Marketplace = None,
    period: QuickPeriod = None,
) -> dict:
    """Every category with its numbers and growth, and net sales by month and category."""
    return run_report(user, organization_id, start, end, marketplace, period,
                      lambda session, filters, as_of: category_report(session, filters))


@router.get("/customers/segments")
def customer_segments(
    user: CurrentUser,
    organization_id: UUID,
    end: date | None = None,
    marketplace: Marketplace = None,
) -> dict:
    """RFM segments of customers on one day (default: the last day with data), with K-Means as a comparison.

    Only customer orders count. Blinkit and Zepto purchase orders have no customer.
    """
    start = end - timedelta(days=364) if end else None
    return run_report(user, organization_id, start, end, marketplace, None,
                      lambda session, filters, as_of: segment_report(
                          session, filters, (data_range(session, organization_id) or (None,))[0]))


def churn_report(session, organization_id: UUID, marketplace: str | None) -> dict:
    """Train or reuse the churn model for this business, then list customers at risk."""
    items, returns = load_activity(session, organization_id)
    found = data_range(session, organization_id)
    if items.empty or not found:
        return {"model": None, "customers": [], "levels": {}, "lost_customers": 0}
    last_day = found[1]
    key = (str(organization_id), last_day, len(items), float(items["value"].sum()), len(returns),
           int(returns["quantity"].sum()) if len(returns) else 0)
    first_day = items["order_day"].min().date()
    result = cached(key, lambda: train_and_score(build_snapshots(items, returns, first_day, last_day)))
    if result is None:
        return {"model": None, "customers": [], "levels": {}, "lost_customers": 0}

    refs = {str(row.id): row for row in session.execute(
        text("select id, external_customer_ref, city from app.customers where organization_id = :org"),
        {"org": organization_id})}
    scored = result["scored"]
    if marketplace:
        scored = scored[scored["marketplace_id"] == marketplace]
    lost = scored[scored["recency_days"] > 365]
    active = scored[scored["recency_days"] <= 365]
    rank = {"High": 0, "Medium": 1, "Low": 2}
    # Within each risk level, the customers worth most come first.
    active = active.assign(order=active["level"].map(rank)).sort_values(
        ["order", "spend_365", "probability"], ascending=[True, False, False])
    customers = []
    for row in active.itertuples():
        ref = refs.get(row.customer_id)
        customers.append({
            "customer": ref.external_customer_ref if ref else row.customer_id,
            "marketplace_id": row.marketplace_id,
            "city": ref.city if ref else None,
            "recency_days": int(row.recency_days),
            "orders_365": int(row.orders_365),
            "spend_365": round(float(row.spend_365), 2),
            "probability": None if pd.isna(row.probability) else round(float(row.probability), 3),
            "level": row.level,
            "reasons": row.reasons,
        })
    levels = {level: {"customers": int((active["level"] == level).sum()),
                      "spend_365": round(float(active.loc[active["level"] == level, "spend_365"].sum()), 2)}
              for level in ("High", "Medium", "Low")}
    model = {name: value for name, value in result.items() if name != "scored"}
    return {"model": model, "levels": levels, "lost_customers": int(len(lost)), "customers": customers}


@router.get("/customers/churn")
def customer_churn(
    user: CurrentUser,
    organization_id: UUID,
    marketplace: Marketplace = None,
) -> dict:
    """Churn risk of each customer who ordered in the last 365 days, with the model's test results.

    Churn: no order in the next 90 days. If the model does not beat the simple rule, or the test
    has fewer than 100 customers in either class, only the simple rule's risk level is given.
    """
    return run_report(user, organization_id, None, None, marketplace, None,
                      lambda session, filters, as_of: churn_report(session, organization_id, marketplace))


def forecast_report(session, organization_id: UUID, marketplace: str | None, measure: str) -> dict:
    """Backtest the forecast models on this business's demand and forecast the next 30 days."""
    found = data_range(session, organization_id)
    demand = forecast.load_demand(session, organization_id, marketplace)
    if not found or demand.empty:
        return {"forecast": None}
    first_day, last_day = found
    key = (str(organization_id), marketplace, measure, first_day, last_day, forecast.data_key(demand))
    result = forecast.cached(key, lambda: forecast.demand_forecast(demand, first_day, last_day, measure))
    return {"forecast": result}


@router.get("/forecasts/demand")
def demand_forecast(
    user: CurrentUser,
    organization_id: UUID,
    marketplace: Marketplace = None,
    measure: Literal["units", "value"] = "units",
) -> dict:
    """Daily demand forecast for the next 30 days, for the whole business and each category.

    Each forecast's model is chosen by rolling backtests and comes with an 80% range built from
    its own past errors. Customer orders only; cancelled items and platform purchase orders are left out.
    """
    return run_report(user, organization_id, None, None, marketplace, None,
                      lambda session, filters, as_of: forecast_report(session, organization_id,
                                                                      marketplace, measure))


def product_forecast_report(session, organization_id: UUID, data: dict | None = None) -> dict:
    """Backtest the product models on this business's weekly demand and forecast the next 4 weeks."""
    found = data_range(session, organization_id)
    data = data if data is not None else product_forecast.load(session, organization_id)
    # Weeks are whole 7-day blocks, so less than a week of data gives nothing to forecast from.
    if not found or data["units"].empty or (found[1] - found[0]).days + 1 < 7:
        return {"forecast": None}
    first_day, last_day = found
    key = ("products", str(organization_id), first_day, last_day,
           forecast.data_key(data["units"]), forecast.data_key(data["stock"]), forecast.data_key(data["products"]))
    result = forecast.cached(key, lambda: product_forecast.product_forecast(data, first_day, last_day))
    return {"forecast": result}


def warm_up(user_id: UUID, organization_id: UUID) -> None:
    """Work out the slow models (product and demand forecasts, churn) after new data arrives.

    Runs in the background once an import's answer has been sent, so the first person to open
    the Forecast, Churn or Advice page does not wait for training. With 50,000 orders that takes
    about 25 seconds. If it fails, the pages simply work the models out when first opened.
    """
    try:
        with user_session(user_id) as session:
            product_forecast_report(session, organization_id)
            forecast_report(session, organization_id, None, "units")
            churn_report(session, organization_id, None)
    except Exception:
        logger.exception("Warming up the models failed for organization %s", organization_id)


@router.get("/forecasts/products")
def products_forecast(user: CurrentUser, organization_id: UUID) -> dict:
    """Weekly demand forecast for the next 4 weeks for each product (style) that sells enough.

    Products below 1 unit a week on average over the last 26 weeks, or with less than 26 weeks of
    history, are labelled "insufficient data". Stockout weeks are not used as zero demand.
    """
    return run_report(user, organization_id, None, None, None, None,
                      lambda session, filters, as_of: product_forecast_report(session, organization_id))


@router.get("/inventory")
def inventory_plan(
    user: CurrentUser,
    organization_id: UUID,
    lead_time_days: Annotated[float | None, Query(ge=1, le=180)] = None,
    lead_time_sd_days: Annotated[float | None, Query(ge=0, le=60)] = None,
    service_level: Annotated[float | None, Query(ge=80, le=99.9)] = None,
    overstock_days: Annotated[int | None, Query(ge=30, le=365)] = None,
) -> dict:
    """Stock, reorder point, safety stock and an alert for each product.

    Lead time is not in the data, so the business's saved stock settings are used (default
    14 ± 4 days). A value given here is used for this view only and is not saved. Expected demand
    comes from the product forecast; slow sellers get a simple minimum stock level instead.
    """
    given = {"lead_time_days": lead_time_days, "lead_time_sd_days": lead_time_sd_days,
             "service_level": service_level, "overstock_days": overstock_days}

    def build(session, filters, as_of):
        found = data_range(session, organization_id)
        data = product_forecast.load(session, organization_id)
        report = product_forecast_report(session, organization_id, data)["forecast"]
        if not found or report is None:
            return {"inventory": None}
        settings, note = inventory.choose_settings(session, organization_id, **given)
        stock = inventory.load_stock(session, organization_id)
        return {"inventory": inventory.plan(report, data, stock, found[1], settings, note)}

    return run_report(user, organization_id, None, None, None, None, build)


@router.get("/analytics/pricing")
def pricing(
    user: CurrentUser,
    organization_id: UUID,
    start: date | None = None,
    end: date | None = None,
    marketplace: Marketplace = None,
    period: QuickPeriod = None,
) -> dict:
    """Break-even price, margin at the current price and discount depth for each product in the period.

    Price sensitivity uses the 52 weeks up to the last day with data, and only where a product sold
    steadily at three or more price levels.
    """
    return run_report(user, organization_id, start, end, marketplace, period,
                      lambda session, filters, as_of: pricing_report(session, filters, as_of))
