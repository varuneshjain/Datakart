"""Sales and profit numbers for one business, calculated in the database.

The definitions follow section 6 of docs/IMPLEMENTATION_PLAN.md and are
written out in docs/METRICS.md. scripts/cross_check_sales.py recalculates
every number with Pandas and also checks the plan's worked example.

Rules used everywhere:
- Dates are Indian Standard Time. An order belongs to the day it was placed.
- Returns, RTO and costs tied to an order count in the period of that order.
- Costs not tied to an order (such as advertising) count on the day they were incurred.
- Selling prices include GST.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text

IST = timezone(timedelta(hours=5, minutes=30))
TOP_PRODUCTS = 10
# Returns can still arrive this long after the last order date.
RETURN_WINDOW_DAYS = 30
ZERO = Decimal(0)

NET_SALES = "coalesce(sum(quantity * unit_selling_price - refund - item_gst) filter (where counted), 0)"

# Group name -> (columns to select, how to group). Fixed text only, never user input.
GROUPS = {
    "total": ("", ""),
    "month": ("date_trunc('month', order_day)::date as month,", "group by 1 order by 1"),
    "marketplace": (
        "marketplace_id, marketplace_name,",
        "group by marketplace_id, marketplace_name, marketplace_order order by marketplace_order",
    ),
    "category": ("category,", f"group by category order by {NET_SALES} desc, category"),
    "product": (
        "style_code, product_name, category,",
        f"group by style_code, product_name, category order by {NET_SALES} desc, style_code limit :top",
    ),
    "all_products": ("style_code,", "group by style_code"),
    "variant": ("sku, size, colour,", "group by sku, size, colour order by sku"),
    "month_category": (
        "date_trunc('month', order_day)::date as month, category,",
        "group by 1, category order by 1, category",
    ),
}
LABELS = ("month", "marketplace_id", "marketplace_name", "category", "style_code", "product_name")

COSTS = """
costs as (
    select variant_id, unit_cost, effective_from,
           lead(effective_from) over (partition by variant_id order by effective_from) as effective_to
    from app.variant_costs
    where organization_id = :org
)
"""

ITEMS = f"""
with {COSTS},
refunds as (
    select order_item_id, sum(quantity) as units, sum(refund_amount) as amount
    from app.returns
    where organization_id = :org
    group by order_item_id
),
item_expenses as (
    select order_item_id, sum(amount) as amount
    from app.expenses
    where organization_id = :org and order_item_id is not null
    group by order_item_id
),
base as (
    select
        o.id as order_id,
        o.order_type,
        o.customer_id,
        o.marketplace_id,
        m.name as marketplace_name,
        m.sort_order as marketplace_order,
        (o.ordered_at at time zone 'Asia/Kolkata')::date as order_day,
        c.name as category,
        p.style_code,
        p.name as product_name,
        i.variant_id,
        v.sku,
        v.size,
        v.colour,
        i.quantity,
        i.unit_selling_price,
        i.gst_rate_percent,
        i.status,
        coalesce(r.units, 0) as returned_units,
        coalesce(r.amount, 0) as refund,
        coalesce(x.amount, 0) as item_expense
    from app.orders o
    join app.marketplaces m on m.id = o.marketplace_id
    join app.order_items i on i.organization_id = o.organization_id and i.order_id = o.id
    join app.product_variants v on v.organization_id = i.organization_id and v.id = i.variant_id
    join app.products p on p.organization_id = v.organization_id and p.id = v.product_id
    join app.categories c on c.organization_id = p.organization_id and c.id = p.category_id
    left join refunds r on r.order_item_id = i.id
    left join item_expenses x on x.order_item_id = i.id
    where o.organization_id = :org
      and o.ordered_at >= :starts and o.ordered_at < :ends
      and (cast(:marketplace as text) is null or o.marketplace_id = :marketplace)
      and (cast(:style_code as text) is null or p.style_code = :style_code)
),
items as (
    select
        b.*,
        b.status not in ('cancelled', 'rto') as counted,
        k.unit_cost,
        (b.quantity * b.unit_selling_price - b.refund)
            * b.gst_rate_percent / (100 + b.gst_rate_percent) as item_gst
    from base b
    left join costs k
        on k.variant_id = b.variant_id
       and b.order_day >= k.effective_from
       and (k.effective_to is null or b.order_day < k.effective_to)
)
"""

SUMS = """
    coalesce(sum(quantity * unit_selling_price) filter (where status <> 'cancelled'), 0) as total_revenue,
    coalesce(sum(refund) filter (where counted), 0) as returns_value,
    coalesce(sum(quantity * unit_selling_price) filter (where status = 'rto'), 0) as rto_value,
    coalesce(sum(item_gst) filter (where counted), 0) as gst,
    coalesce(sum((quantity - returned_units) * unit_cost) filter (where counted and unit_cost is not null), 0)
        as product_cost,
    coalesce(sum(quantity * unit_selling_price - refund - item_gst)
             filter (where counted and unit_cost is not null), 0) as costed_net_sales,
    coalesce(sum(item_expense), 0) as item_expenses,
    count(distinct order_id) as total_orders,
    count(distinct order_id) filter (where order_type = 'consumer') as consumer_orders,
    count(distinct order_id) filter (where order_type = 'consumer' and status <> 'cancelled')
        as consumer_orders_kept,
    coalesce(sum(quantity * unit_selling_price)
             filter (where order_type = 'consumer' and status <> 'cancelled'), 0) as consumer_revenue,
    coalesce(sum(quantity - returned_units) filter (where counted), 0) as units_sold,
    coalesce(sum(returned_units) filter (where counted), 0) as returned_units,
    coalesce(sum(quantity) filter (where status in ('delivered', 'returned')), 0) as delivered_units,
    coalesce(sum(quantity) filter (where status in ('shipped', 'delivered', 'returned', 'rto')), 0)
        as shipped_units,
    coalesce(sum(quantity) filter (where status = 'rto'), 0) as rto_units,
    coalesce(sum(quantity) filter (where status = 'cancelled'), 0) as cancelled_units
"""

# Every cost in the period, with what it is tied to. Costs tied to an order item
# are already inside the items above; they are listed here only for the breakdown by type.
EXPENSES = """
select linked, marketplace_id, date_trunc('month', day)::date as month, expense_type, sum(amount) as amount
from (
    select 'item' as linked, o.marketplace_id, (o.ordered_at at time zone 'Asia/Kolkata')::date as day,
           e.expense_type, e.amount
    from app.expenses e
    join app.order_items i on i.organization_id = e.organization_id and i.id = e.order_item_id
    join app.orders o on o.organization_id = i.organization_id and o.id = i.order_id
    where e.organization_id = :org and o.ordered_at >= :starts and o.ordered_at < :ends
    union all
    select 'order', o.marketplace_id, (o.ordered_at at time zone 'Asia/Kolkata')::date, e.expense_type, e.amount
    from app.expenses e
    join app.orders o on o.organization_id = e.organization_id and o.id = e.order_id
    where e.organization_id = :org and o.ordered_at >= :starts and o.ordered_at < :ends
    union all
    select 'none', e.marketplace_id, e.incurred_on, e.expense_type, e.amount
    from app.expenses e
    where e.organization_id = :org and e.order_id is null and e.order_item_id is null
      and e.incurred_on >= :start_day and e.incurred_on <= :end_day
) costs
where cast(:marketplace as text) is null or marketplace_id = :marketplace
group by 1, 2, 3, 4
"""

INVENTORY = f"""
with {COSTS},
daily as (
    select s.snapshot_date, sum(s.on_hand * k.unit_cost) as value, count(*) filter (where k.unit_cost is null) as missing
    from app.inventory_snapshots s
    left join costs k
        on k.variant_id = s.variant_id
       and s.snapshot_date >= k.effective_from
       and (k.effective_to is null or s.snapshot_date < k.effective_to)
    where s.organization_id = :org and s.snapshot_date >= :start_day and s.snapshot_date <= :end_day
    group by s.snapshot_date
)
select avg(value) as average_value, count(*) as days, coalesce(sum(missing), 0) as missing from daily
"""


@dataclass(frozen=True)
class Filters:
    organization_id: UUID
    start: date
    end: date  # included
    marketplace: str | None = None
    style_code: str | None = None  # one product only

    def params(self) -> dict:
        return {
            "org": self.organization_id,
            "starts": datetime.combine(self.start, time(), IST),
            "ends": datetime.combine(self.end + timedelta(days=1), time(), IST),
            "start_day": self.start,
            "end_day": self.end,
            "marketplace": self.marketplace,
            "style_code": self.style_code,
            "top": TOP_PRODUCTS,
        }

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def previous(self) -> "Filters":
        """The period of the same length just before this one."""
        return Filters(self.organization_id, self.start - timedelta(days=self.days),
                       self.start - timedelta(days=1), self.marketplace, self.style_code)


def money(value) -> float:
    return float(Decimal(value).quantize(Decimal("0.01")))


def share(part, whole, places: int = 1) -> float | None:
    """part ÷ whole × 100, or None when whole is zero."""
    whole = Decimal(whole)
    if whole == 0:
        return None
    return round(float(Decimal(part) * 100 / whole), places)


def summary(row, other_expenses: Decimal | None = ZERO) -> dict:
    """Turn summed columns into the numbers people see.

    other_expenses are costs not tied to an order item. None means they cannot be
    assigned to this group (a category or product), so net profit is not shown.
    """
    d = {key: Decimal(row[key]) for key in (
        "total_revenue", "returns_value", "rto_value", "gst", "product_cost",
        "costed_net_sales", "item_expenses", "consumer_revenue")}
    n = {key: int(row[key]) for key in (
        "total_orders", "consumer_orders", "consumer_orders_kept", "units_sold", "returned_units",
        "delivered_units", "shipped_units", "rto_units", "cancelled_units")}

    net_sales = d["total_revenue"] - d["returns_value"] - d["rto_value"] - d["gst"]
    gross_profit = d["costed_net_sales"] - d["product_cost"]
    if other_expenses is None:
        expenses = net_profit = None
    else:
        expenses = d["item_expenses"] + other_expenses
        net_profit = gross_profit - expenses
    cancelled_orders = n["consumer_orders"] - n["consumer_orders_kept"]
    return {
        "total_revenue": money(d["total_revenue"]),
        "returns_value": money(d["returns_value"]),
        "rto_value": money(d["rto_value"]),
        "gst": money(d["gst"]),
        "net_sales": money(net_sales),
        "product_cost": money(d["product_cost"]),
        "gross_profit": money(gross_profit),
        "gross_margin": share(gross_profit, net_sales),
        "expenses": None if expenses is None else money(expenses),
        "net_profit": None if net_profit is None else money(net_profit),
        "profit_margin": None if net_profit is None else share(net_profit, net_sales),
        "cost_coverage": share(d["costed_net_sales"], net_sales),
        "total_orders": n["total_orders"],
        "cancelled_orders": cancelled_orders,
        "cancellation_rate": share(cancelled_orders, n["consumer_orders"]),
        "units_sold": n["units_sold"],
        "average_order_value": (money(d["consumer_revenue"] / n["consumer_orders_kept"])
                                if n["consumer_orders_kept"] else None),
        "returned_units": n["returned_units"],
        "delivered_units": n["delivered_units"],
        "return_rate": share(n["returned_units"], n["delivered_units"]),
        "shipped_units": n["shipped_units"],
        "rto_units": n["rto_units"],
        "rto_rate": share(n["rto_units"], n["shipped_units"]),
        "cancelled_units": n["cancelled_units"],
    }


EMPTY = {key: 0 for key in (
    "total_revenue", "returns_value", "rto_value", "gst", "product_cost", "costed_net_sales",
    "item_expenses", "consumer_revenue", "total_orders", "consumer_orders", "consumer_orders_kept",
    "units_sold", "returned_units", "delivered_units", "shipped_units", "rto_units", "cancelled_units")}


def grouped_rows(session, filters: Filters, group: str):
    select, group_by = GROUPS[group]
    return session.execute(
        text(f"{ITEMS} select {select} {SUMS} from items {group_by}"), filters.params()
    ).mappings().all()


def expense_rows(session, filters: Filters) -> list[dict]:
    return [dict(row) for row in session.execute(text(EXPENSES), filters.params()).mappings()]


def other_expenses(rows: list[dict], key: str | None = None) -> dict:
    """Costs not tied to an order item, added up per key (or in total when key is None)."""
    totals: dict = defaultdict(lambda: ZERO)
    for row in rows:
        if row["linked"] != "item":
            totals[row[key] if key else None] += Decimal(row["amount"])
    return totals


def months_between(start: date, end: date) -> list[date]:
    month = date(start.year, start.month, 1)
    months = []
    while month <= end:
        months.append(month)
        month = date(month.year + month.month // 12, month.month % 12 + 1, 1)
    return months


def month_end(month: date) -> date:
    return date(month.year + month.month // 12, month.month % 12 + 1, 1) - timedelta(days=1)


def inventory_turnover(session, filters: Filters, product_cost: float) -> float | None:
    """Cost of units sold ÷ average daily stock at cost, scaled to a year."""
    if filters.marketplace:
        return None  # stock is not held per marketplace
    row = session.execute(text(INVENTORY), filters.params()).one()
    if not row.days or not row.average_value or row.missing:
        return None
    return round(product_cost / float(row.average_value) * 365 / filters.days, 1)


def data_range(session, organization_id: UUID) -> tuple[date, date] | None:
    first, last = session.execute(
        text(
            "select min((ordered_at at time zone 'Asia/Kolkata')::date), "
            "max((ordered_at at time zone 'Asia/Kolkata')::date) "
            "from app.orders where organization_id = :org"
        ),
        {"org": organization_id},
    ).one()
    return (first, last) if first else None


def totals(session, filters: Filters) -> tuple[dict, list[dict]]:
    expenses = expense_rows(session, filters)
    result = summary(grouped_rows(session, filters, "total")[0], other_expenses(expenses)[None])
    return result, expenses


def sales_report(session, filters: Filters, as_of: date | None = None) -> dict:
    """Everything the dashboard shows. as_of is the last day with data, for the provisional flag."""
    as_of = as_of or filters.end
    open_from = as_of - timedelta(days=RETURN_WINDOW_DAYS)
    now, expenses = totals(session, filters)
    before, _ = totals(session, filters.previous())

    by_type: dict = defaultdict(lambda: ZERO)
    for row in expenses:
        by_type[row["expense_type"]] += Decimal(row["amount"])
    now["expenses_by_type"] = {key: money(value) for key, value in sorted(by_type.items())}
    now["inventory_turnover"] = inventory_turnover(session, filters, now["product_cost"])
    now["sales_growth"] = (round((now["net_sales"] / before["net_sales"] - 1) * 100, 1)
                           if before["net_sales"] else None)

    month_costs = other_expenses(expenses, "month")
    found = {row["month"]: row for row in grouped_rows(session, filters, "month")}
    by_month = []
    for month in months_between(filters.start, filters.end):
        numbers = summary(found.get(month, EMPTY), month_costs.get(month, ZERO))
        by_month.append({"month": month.strftime("%Y-%m"), **numbers,
                         "provisional": min(month_end(month), filters.end) > open_from})

    market_costs = other_expenses(expenses, "marketplace_id")
    by_marketplace = [
        {key: row[key] for key in LABELS if key in row} | summary(row, market_costs.get(row["marketplace_id"], ZERO))
        for row in grouped_rows(session, filters, "marketplace")
    ]
    unassigned = market_costs.get(None, ZERO)

    def without_net_profit(group: str) -> list[dict]:
        return [{key: row[key] for key in LABELS if key in row} | summary(row, None)
                for row in grouped_rows(session, filters, group)]

    return {
        "provisional": filters.end > open_from,
        "return_window_days": RETURN_WINDOW_DAYS,
        "totals": now,
        "previous_totals": before,
        "by_month": by_month,
        "by_marketplace": by_marketplace,
        "costs_not_tied_to_a_marketplace": money(unassigned),
        "by_category": without_net_profit("category"),
        "top_products": without_net_profit("product"),
    }
