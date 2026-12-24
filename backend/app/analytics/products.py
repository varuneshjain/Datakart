"""Product and category numbers, built on the same SQL as the sales report.

Definitions are in docs/METRICS.md (section "Products and categories").
Every product of the business is listed, also those with no sales, so the
product totals always add up to the overview totals.
"""

from dataclasses import replace

from sqlalchemy import text

from app.analytics.sales import EMPTY, Filters, grouped_rows, money, months_between, share, summary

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
        # Each part's percentile, or None where the product has no value for it.
        product["score_breakdown"] = {name: (round(parts[name][code], 1) if code in parts[name] else None)
                                      for name in weights}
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



PRODUCT = """
select p.style_code, p.name as product_name, c.name as category, p.data_source
from app.products p
join app.categories c on c.organization_id = p.organization_id and c.id = p.category_id
where p.organization_id = :org and p.style_code = :style_code
"""

# Each variant with its MRP, the cost in force on the period's last day, and its
# stock on the last snapshot day on or before the period's end.
VARIANTS = """
with day as (
    select max(snapshot_date) as d from app.inventory_snapshots
    where organization_id = :org and snapshot_date <= :end_day
)
select v.sku, v.size, v.colour, v.mrp,
       (select k.unit_cost from app.variant_costs k
         where k.organization_id = v.organization_id and k.variant_id = v.id and k.effective_from <= :end_day
         order by k.effective_from desc limit 1) as unit_cost,
       (select sum(s.on_hand) from app.inventory_snapshots s
         where s.organization_id = v.organization_id and s.variant_id = v.id
           and s.snapshot_date = (select d from day)) as stock_units,
       (select d from day) as stock_date
from app.product_variants v
join app.products p on p.organization_id = v.organization_id and p.id = v.product_id
where v.organization_id = :org and p.style_code = :style_code
order by v.sku
"""


def with_order_costs(row) -> dict:
    """The numbers plus costs tied to this product's own order items (commission, shipping,
    fees, return shipping, damaged returns) and what is left after them. Advertising and
    other costs not tied to an order are left out, as they cannot be split by product."""
    numbers = summary(row, None)
    costs = money(row["item_expenses"])
    left = round(numbers["gross_profit"] - costs, 2)
    return {**numbers, "order_costs": costs, "after_order_costs": left,
            "after_order_costs_margin": share(left, numbers["net_sales"])}


def product_detail(session, filters: Filters, weights: dict[str, int]) -> dict | None:
    """One product: its numbers, trend, marketplaces, variants and score. None if it does not exist."""
    params = {**filters.params(), "style_code": filters.style_code}
    info = session.execute(text(PRODUCT), params).mappings().first()
    if info is None:
        return None
    one = filters if filters.style_code else replace(filters, style_code=info["style_code"])

    totals = with_order_costs((grouped_rows(session, one, "total") or [EMPTY])[0])
    before = summary((grouped_rows(session, one.previous(), "total") or [EMPTY])[0], None)
    totals["growth"] = growth(totals["net_sales"], before["net_sales"])

    found = {row["month"]: row for row in grouped_rows(session, one, "month")}
    by_month = [{"month": month.strftime("%Y-%m"), **summary(found.get(month, EMPTY), None)}
                for month in months_between(one.start, one.end)]
    by_marketplace = [{"marketplace_id": row["marketplace_id"], "marketplace_name": row["marketplace_name"],
                       **with_order_costs(row)} for row in grouped_rows(session, one, "marketplace")]

    sold = {row["sku"]: with_order_costs(row) for row in grouped_rows(session, one, "variant")}
    variants, stock_date = [], None
    for row in session.execute(text(VARIANTS), params).mappings():
        numbers = sold.get(row["sku"]) or with_order_costs(EMPTY)
        stock_date = row["stock_date"]
        units = int(row["stock_units"]) if row["stock_units"] is not None else None
        daily = numbers["units_sold"] / one.days
        variants.append({
            "sku": row["sku"], "size": row["size"], "colour": row["colour"],
            "mrp": float(row["mrp"]),
            "unit_cost": float(row["unit_cost"]) if row["unit_cost"] is not None else None,
            **numbers,
            "stock_units": units,
            "days_of_cover": round(units / daily) if units is not None and daily > 0 else None,
        })

    # The score compares this product with every other product of the business.
    everyone = product_report(session, replace(one, style_code=None), weights)["products"]
    me = next(p for p in everyone if p["style_code"] == info["style_code"])
    scored = sorted((p for p in everyone if p["score"] is not None), key=lambda p: (-p["score"], p["style_code"]))
    rank = next((i + 1 for i, p in enumerate(scored) if p["style_code"] == info["style_code"]), None)

    stock_known = [v["stock_units"] for v in variants if v["stock_units"] is not None]
    return {
        "product": {"style_code": info["style_code"], "product_name": info["product_name"],
                    "category": info["category"]},
        "weights": weights,
        "totals": totals,
        "previous_totals": before,
        "score": {"value": me["score"], "parts_used": me["score_parts"], "breakdown": me["score_breakdown"],
                  "rank": rank, "out_of": len(scored)},
        "stock_date": stock_date.isoformat() if stock_date else None,
        "stock_units": sum(stock_known) if stock_known else None,
        "days_of_cover": me["days_of_cover"],
        "by_month": by_month,
        "by_marketplace": by_marketplace,
        "variants": variants,
    }
