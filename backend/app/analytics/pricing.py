"""Pricing per product (style): break-even price, margin at the current price, discount depth,
and price sensitivity where the data allows it. Definitions are in docs/METRICS.md ("Pricing").

Break-even price. For one product over the period, with every price scaled by the same factor
(so returns, RTO, GST and commission keep the same share of the price):

    profit per unit at price p = p × (k × (1 − γ) − a) − F ÷ U

    U  units ordered (not cancelled)
    k  share of revenue kept after returns and RTO
    γ  share of the kept value that is GST
    a  commission as a share of revenue
    F  product cost of units kept + every other cost tied to its order items (shipping, fees,
       write-offs), which do not grow with the price

At the current average price this gives exactly the profit on the Products page before
advertising, because each term is built from the same sums. The break-even price is
F ÷ (U × (k × (1 − γ) − a)).

Price sensitivity. Weekly units against the week's average price (as a share of the listed
price), with the rest of the category's weekly units as a control for sale events and seasons,
fitted as a Poisson regression. It is shown only for products that sell steadily at three or
more price levels, and stated as "no clear link" when the range includes zero.
"""

import math
import warnings
from datetime import timedelta

import numpy as np
import pandas as pd
from sqlalchemy import text

from app.analytics.sales import COSTS, Filters

MIN_UNITS = 10                  # units ordered in the period before a break-even price is shown
THIN_HEADROOM = 0.10            # price can fall less than 10% before a loss: "thin margin"
SENSITIVITY_WEEKS = 52
MIN_PRICE_LEVELS = 3            # price levels (5% of the listed price wide) ...
MIN_WEEKS_PER_LEVEL = 3         # ... each seen in at least this many weeks
MIN_WEEKS_WITH_SALES = 26
MIN_SHARE_OF_WEEKS_WITH_SALES = 0.8
LEVEL_WIDTH = 0.05
CONFIDENCE = 0.90

PRICING = f"""
with {COSTS},
refunds as (
    select order_item_id, sum(quantity) as units, sum(refund_amount) as amount
    from app.returns where organization_id = :org group by order_item_id
),
item_costs as (
    select order_item_id,
           sum(amount) filter (where expense_type = 'commission') as commission,
           sum(amount) filter (where expense_type <> 'commission') as other
    from app.expenses
    where organization_id = :org and order_item_id is not null
    group by order_item_id
),
items as (
    select p.style_code, p.name as product_name, c.name as category,
           i.quantity, i.unit_selling_price, v.mrp, i.gst_rate_percent, i.status,
           coalesce(r.units, 0) as returned_units, coalesce(r.amount, 0) as refund,
           coalesce(x.commission, 0) as commission, coalesce(x.other, 0) as other_costs,
           k.unit_cost,
           i.status not in ('cancelled', 'rto') as counted
    from app.orders o
    join app.order_items i on i.organization_id = o.organization_id and i.order_id = o.id
    join app.product_variants v on v.organization_id = i.organization_id and v.id = i.variant_id
    join app.products p on p.organization_id = v.organization_id and p.id = v.product_id
    join app.categories c on c.organization_id = p.organization_id and c.id = p.category_id
    left join refunds r on r.order_item_id = i.id
    left join item_costs x on x.order_item_id = i.id
    left join costs k on k.variant_id = i.variant_id
        and (o.ordered_at at time zone 'Asia/Kolkata')::date >= k.effective_from
        and (k.effective_to is null or (o.ordered_at at time zone 'Asia/Kolkata')::date < k.effective_to)
    where o.organization_id = :org
      and o.ordered_at >= :starts and o.ordered_at < :ends
      and (cast(:marketplace as text) is null or o.marketplace_id = :marketplace)
)
select style_code, product_name, category,
    coalesce(sum(quantity) filter (where status <> 'cancelled'), 0) as units,
    coalesce(sum(quantity * unit_selling_price) filter (where status <> 'cancelled'), 0) as revenue,
    coalesce(sum(quantity * mrp) filter (where status <> 'cancelled'), 0) as list_value,
    coalesce(sum(refund) filter (where counted), 0) as returns_value,
    coalesce(sum(quantity * unit_selling_price) filter (where status = 'rto'), 0) as rto_value,
    coalesce(sum((quantity * unit_selling_price - refund) * gst_rate_percent / (100 + gst_rate_percent))
             filter (where counted), 0) as gst,
    coalesce(sum((quantity - returned_units) * unit_cost) filter (where counted), 0) as product_cost,
    count(*) filter (where counted and unit_cost is null) as items_without_cost,
    coalesce(sum(commission), 0) as commission,
    coalesce(sum(other_costs), 0) as other_costs,
    min(unit_selling_price) filter (where status <> 'cancelled') as lowest_price,
    max(unit_selling_price) filter (where status <> 'cancelled') as highest_price
from items
group by style_code, product_name, category
"""

# Weekly units and average price as a share of the listed price, per product, all of the
# business's customer and platform orders that were not cancelled.
WEEKLY = """
select p.style_code, c.name as category,
       floor(((o.ordered_at at time zone 'Asia/Kolkata')::date - cast(:first_day as date)) / 7)::int as week,
       sum(i.quantity) as units,
       sum(i.quantity * i.unit_selling_price) as value,
       sum(i.quantity * v.mrp) as list_value
from app.orders o
join app.order_items i on i.organization_id = o.organization_id and i.order_id = o.id
join app.product_variants v on v.organization_id = i.organization_id and v.id = i.variant_id
join app.products p on p.organization_id = v.organization_id and p.id = v.product_id
join app.categories c on c.organization_id = p.organization_id and c.id = p.category_id
where o.organization_id = :org and i.status <> 'cancelled'
  and o.ordered_at >= :starts and o.ordered_at < :ends
  and (cast(:marketplace as text) is null or o.marketplace_id = :marketplace)
group by 1, 2, 3
"""


def economics(row) -> dict:
    """Break-even price, margin and discount for one product's period sums."""
    units = float(row["units"])
    revenue = float(row["revenue"])
    kept = revenue - float(row["returns_value"]) - float(row["rto_value"])
    gst = float(row["gst"])
    net_sales = kept - gst
    commission = float(row["commission"])
    fixed = float(row["product_cost"]) + float(row["other_costs"])
    profit = net_sales - commission - fixed
    price = revenue / units if units else None
    list_price = float(row["list_value"]) / units if units else None
    out = {
        "units": int(units),
        "revenue": round(revenue, 2),
        "net_sales": round(net_sales, 2),
        "profit": round(profit, 2),
        "average_price": None if price is None else round(price, 2),
        "list_price": None if list_price is None else round(list_price, 2),
        "discount": None if not list_price else round(1 - price / list_price, 4),
        "lowest_price": None if row["lowest_price"] is None else float(row["lowest_price"]),
        "highest_price": None if row["highest_price"] is None else float(row["highest_price"]),
        "margin": round(profit / net_sales, 4) if net_sales > 0 else None,
        "profit_per_unit": round(profit / units, 2) if units else None,
        "kept_share": round(kept / revenue, 4) if revenue else None,
        "commission_share": round(commission / revenue, 4) if revenue else None,
        "fixed_cost_per_unit": round(fixed / units, 2) if units else None,
        "break_even_price": None,
        "headroom": None,
        "max_discount": None,
        "status": "ok",
    }
    if int(row["items_without_cost"]) > 0:
        out["status"] = "cost_missing"
        return out
    if units < MIN_UNITS:
        out["status"] = "too_few_sales"
        return out
    # What one rupee of price leaves after returns, RTO, GST and commission.
    per_rupee = (kept / revenue) * (1 - gst / kept if kept else 0) - commission / revenue
    if per_rupee <= 0:
        out["status"] = "never_profitable"
        return out
    break_even = fixed / units / per_rupee
    out["break_even_price"] = round(break_even, 2)
    out["headroom"] = round(1 - break_even / price, 4)
    out["max_discount"] = round(1 - break_even / list_price, 4) if list_price else None
    if price < break_even:
        out["status"] = "below_break_even"
    elif out["headroom"] < THIN_HEADROOM:
        out["status"] = "thin"
    return out


def sensitivity(weekly: pd.DataFrame, style: str, weeks: int) -> dict:
    """How weekly units move with price for one product, or why it cannot be said."""
    from statsmodels.api import GLM, add_constant, families

    mine = weekly[weekly["style_code"] == style]
    result = {"status": "not_enough_data", "price_levels": 0, "elasticity": None, "low": None, "high": None,
              "weeks": int(len(mine))}
    if mine.empty:
        return result
    category = mine["category"].iloc[0]
    others = (weekly[(weekly["category"] == category) & (weekly["style_code"] != style)]
              .groupby("week")["units"].sum())
    first = int(mine["week"].min())
    span = weeks - first
    relative = mine["value"] / mine["list_value"]
    levels = (relative / LEVEL_WIDTH).round().astype(int)
    counts = levels.value_counts()
    result["price_levels"] = int((counts >= MIN_WEEKS_PER_LEVEL).sum())
    if (len(mine) < MIN_WEEKS_WITH_SALES or span <= 0 or len(mine) / span < MIN_SHARE_OF_WEEKS_WITH_SALES
            or result["price_levels"] < MIN_PRICE_LEVELS or others.empty):
        return result

    x = pd.DataFrame({"log_price": np.log(relative.to_numpy()),
                      "log_category": np.log(others.reindex(mine["week"]).fillna(0).to_numpy() + 1)})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = GLM(mine["units"].to_numpy(dtype=float), add_constant(x), family=families.Poisson()).fit()
    low, high = fit.conf_int(alpha=1 - CONFIDENCE).loc["log_price"]
    value = float(fit.params["log_price"])
    result.update(elasticity=round(value, 2), low=round(float(low), 2), high=round(float(high), 2),
                  status="clear" if high < 0 or low > 0 else "unclear")
    return result


def pricing_report(session, filters: Filters, last_day) -> dict:
    rows = session.execute(text(PRICING), filters.params()).mappings().all()
    end = last_day or filters.end
    first_day = end - timedelta(days=7 * SENSITIVITY_WEEKS - 1)
    week_filters = Filters(filters.organization_id, first_day, end, filters.marketplace)
    params = {**week_filters.params(), "first_day": first_day}
    weekly = pd.DataFrame(session.execute(text(WEEKLY), params).mappings().all(),
                          columns=["style_code", "category", "week", "units", "value", "list_value"])
    for column in ("units", "value", "list_value"):
        weekly[column] = weekly[column].astype(float)

    products = []
    for row in rows:
        item = {"style_code": row["style_code"], "product_name": row["product_name"], "category": row["category"],
                **economics(row)}
        item["sensitivity"] = sensitivity(weekly, row["style_code"], SENSITIVITY_WEEKS)
        products.append(item)
    rank = {"below_break_even": 0, "never_profitable": 0, "thin": 1, "ok": 2, "cost_missing": 3, "too_few_sales": 4}
    products.sort(key=lambda p: (rank[p["status"]], p["headroom"] if p["headroom"] is not None else math.inf,
                                 -p["revenue"]))
    counts = {status: sum(p["status"] == status for p in products) for status in rank}
    return {
        "products": products,
        "counts": counts,
        "rules": {"min_units": MIN_UNITS, "thin_headroom": THIN_HEADROOM, "sensitivity_weeks": SENSITIVITY_WEEKS,
                  "min_price_levels": MIN_PRICE_LEVELS, "level_width": LEVEL_WIDTH, "confidence": CONFIDENCE},
        "sensitivity_period": {"start": first_day.isoformat(), "end": end.isoformat()},
    }
