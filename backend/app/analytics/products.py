"""Product and category numbers, built on the same SQL as the sales report.

Definitions are in docs/METRICS.md (section "Products and categories").
Every product of the business is listed, also those with no sales, so the
product totals always add up to the overview totals.
"""

from sqlalchemy import text

from app.analytics.sales import EMPTY, Filters, grouped_rows, months_between, summary

# Default weights of the product score, in percent. People can change them.
DEFAULT_WEIGHTS = {"net_sales": 40, "gross_margin": 30, "growth": 15, "return_rate": 15}
# A list needs enough sales for its rate to mean something.
MIN_UNITS_FOR_MARGIN = 10
MIN_DELIVERED_FOR_RETURNS = 20
# Stock that lasts longer than this at the period's pace is a slow mover.
SLOW_COVER_DAYS = 90
LIST_SIZE = 10

CATALOGUE = """
select p.style_code, p.name as product_name, c.name as category
from app.products p
join app.categories c on c.organization_id = p.organization_id and c.id = p.category_id
where p.organization_id = :org
order by p.style_code
"""

# Stock per product on the last snapshot day on or before the period's end.
STOCK = """
with day as (
    select max(snapshot_date) as d from app.inventory_snapshots
    where organization_id = :org and snapshot_date <= :end_day
)
select p.style_code, sum(s.on_hand) as units, (select d from day) as stock_date
from app.inventory_snapshots s
join app.product_variants v on v.organization_id = s.organization_id and v.id = s.variant_id
join app.products p on p.organization_id = v.organization_id and p.id = v.product_id
where s.organization_id = :org and s.snapshot_date = (select d from day)
group by p.style_code
"""


def growth(now: float, before: float) -> float | None:
    """Net sales change in percent; None when there was nothing before."""
    return round((now / before - 1) * 100, 1) if before > 0 else None


def percentiles(values: dict[str, float], higher_is_better: bool = True) -> dict[str, float]:
    """Percent rank 0–100 of each value among the others. Ties share their average rank."""
    ordered = sorted(values.items(), key=lambda item: item[1])
    n = len(ordered)
    result: dict[str, float] = {}
    i = 0
    while i < n:
        j = i
        while j + 1 < n and ordered[j + 1][1] == ordered[i][1]:
            j += 1
        rank = (i + j) / 2  # 0-based average rank of the tie group
        pct = 100.0 if n == 1 else rank / (n - 1) * 100
        for key, _ in ordered[i:j + 1]:
            result[key] = pct if higher_is_better else 100 - pct
        i = j + 1
    return result


def scores(products: list[dict], weights: dict[str, int]) -> None:
    """Add score (0–100) and score_parts to each product that sold in the period.

    Each part is the product's percentile among those products. A part the
    product has no value for (no earlier sales, nothing delivered) is left out,
    and the other weights count for more.
    """
    sold = [p for p in products if p["total_orders"] > 0]
    parts = {
        "net_sales": percentiles({p["style_code"]: p["net_sales"] for p in sold}),
        "gross_margin": percentiles(
            {p["style_code"]: p["gross_margin"] for p in sold if p["gross_margin"] is not None}),
        "growth": percentiles({p["style_code"]: p["growth"] for p in sold if p["growth"] is not None}),
        "return_rate": percentiles(
            {p["style_code"]: p["return_rate"] for p in sold if p["return_rate"] is not None},
            higher_is_better=False),
    }
    for product in products:
        code = product["style_code"]
        used = {name: weight for name, weight in weights.items() if weight > 0 and code in parts[name]}
        total = sum(used.values())
        if product["total_orders"] == 0 or total == 0:
            product["score"], product["score_parts"] = None, 0
            continue
        product["score"] = round(sum(parts[name][code] * w for name, w in used.items()) / total, 1)
        product["score_parts"] = len(used)


def product_report(session, filters: Filters, weights: dict[str, int]) -> dict:
    params = filters.params()
    now = {row["style_code"]: row for row in grouped_rows(session, filters, "all_products")}
    before = {row["style_code"]: row for row in grouped_rows(session, filters.previous(), "all_products")}
    stock_rows = session.execute(text(STOCK), params).mappings().all()
    stock = {row["style_code"]: int(row["units"]) for row in stock_rows}
    stock_date = stock_rows[0]["stock_date"] if stock_rows else None

    products = []
    for row in session.execute(text(CATALOGUE), params).mappings():
        code = row["style_code"]
        numbers = summary(now.get(code, EMPTY), None)
        earlier = summary(before.get(code, EMPTY), None)
        units = stock.get(code) if stock_date else None
        daily = numbers["units_sold"] / filters.days
        products.append({
            "style_code": code,
            "product_name": row["product_name"],
            "category": row["category"],
            **numbers,
            "previous_net_sales": earlier["net_sales"],
            "growth": growth(numbers["net_sales"], earlier["net_sales"]),
            "stock_units": units,
            "days_of_cover": round(units / daily) if units is not None and daily > 0 else None,
        })
    scores(products, weights)

    def top(rows: list[dict], key: str) -> list[str]:
        return [p["style_code"] for p in sorted(rows, key=lambda p: (-p[key], p["style_code"]))[:LIST_SIZE]]

    slow = [p for p in products if p["stock_units"] and (p["units_sold"] == 0
            or (p["days_of_cover"] is not None and p["days_of_cover"] > SLOW_COVER_DAYS))]
    slow.sort(key=lambda p: (p["units_sold"] > 0, -(p["days_of_cover"] or 0), -p["stock_units"], p["style_code"]))

    return {
        "weights": weights,
        "thresholds": {
            "min_units_for_margin": MIN_UNITS_FOR_MARGIN,
            "min_delivered_for_returns": MIN_DELIVERED_FOR_RETURNS,
            "slow_cover_days": SLOW_COVER_DAYS,
        },
        "stock_date": stock_date.isoformat() if stock_date else None,
        "products": sorted(products, key=lambda p: (-p["net_sales"], p["style_code"])),
        "lists": {
            "best_sellers": top([p for p in products if p["net_sales"] > 0], "net_sales"),
            "slow_movers": [p["style_code"] for p in slow[:LIST_SIZE]],
            "high_margin": top([p for p in products if p["units_sold"] >= MIN_UNITS_FOR_MARGIN
                                and p["gross_margin"] is not None], "gross_margin"),
            "high_return": top([p for p in products if p["delivered_units"] >= MIN_DELIVERED_FOR_RETURNS
                                and p["return_rate"] is not None], "return_rate"),
        },
    }


def category_report(session, filters: Filters) -> dict:
    now = grouped_rows(session, filters, "category")
    before = {row["category"]: row for row in grouped_rows(session, filters.previous(), "category")}
    total = sum(summary(row, None)["net_sales"] for row in now)
    categories = []
    for row in now:
        numbers = summary(row, None)
        earlier = summary(before.get(row["category"], EMPTY), None)
        categories.append({
            "category": row["category"],
            **numbers,
            "previous_net_sales": earlier["net_sales"],
            "growth": growth(numbers["net_sales"], earlier["net_sales"]),
            "share_of_net_sales": round(numbers["net_sales"] * 100 / total, 1) if total > 0 else None,
        })

    by_cell = {(row["month"], row["category"]): summary(row, None)["net_sales"]
               for row in grouped_rows(session, filters, "month_category")}
    names = [c["category"] for c in categories]
    trend = [{"month": month.strftime("%Y-%m"),
              "net_sales": {name: by_cell.get((month, name), 0.0) for name in names}}
             for month in months_between(filters.start, filters.end)]
    return {"categories": categories, "trend": trend}

