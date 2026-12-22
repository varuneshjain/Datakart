"""Sales numbers for one business, calculated in the database.

Every number on the dashboard comes from here. The definitions are in
docs/METRICS.md, and scripts/cross_check_sales.py recalculates them with
Pandas to prove the SQL is right.

Rules used everywhere:
- Dates are Indian Standard Time. An order belongs to the day it was placed.
- Cancelled items and RTO items (sent back before delivery) are not sales.
- A return is counted against the period of its order, so a month's
  numbers do not change meaning when returns arrive later.
- Selling prices already include GST.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text

IST = timezone(timedelta(hours=5, minutes=30))
TOP_PRODUCTS = 10

# Group name -> (columns to select, columns to group by). Fixed text only,
# never anything the user typed.
GROUPS = {
    "total": ("", ""),
    "month": ("date_trunc('month', order_day)::date as month,", "group by 1 order by 1"),
    "marketplace": (
        "marketplace_id, marketplace_name,",
        "group by marketplace_id, marketplace_name, marketplace_order order by marketplace_order",
    ),
    "category": ("category,", "group by category order by net_sales desc, category"),
    "product": (
        "style_code, product_name, category,",
        "group by style_code, product_name, category order by net_sales desc, style_code limit :top",
    ),
}

LABELS = ("month", "marketplace_id", "marketplace_name", "category", "style_code", "product_name")

ITEMS = """
with refunds as (
    select order_item_id, sum(quantity) as units, sum(refund_amount) as amount
    from app.returns
    where organization_id = :org
    group by order_item_id
),
items as (
    select
        o.id as order_id,
        o.marketplace_id,
        m.name as marketplace_name,
        m.sort_order as marketplace_order,
        (o.ordered_at at time zone 'Asia/Kolkata')::date as order_day,
        c.name as category,
        p.style_code,
        p.name as product_name,
        i.quantity,
        i.unit_selling_price,
        i.gst_rate_percent,
        i.status,
        i.status not in ('cancelled', 'rto') as counted,
        coalesce(r.units, 0) as returned_units,
        coalesce(r.amount, 0) as refund
    from app.orders o
    join app.marketplaces m on m.id = o.marketplace_id
    join app.order_items i on i.organization_id = o.organization_id and i.order_id = o.id
    join app.product_variants v on v.organization_id = i.organization_id and v.id = i.variant_id
    join app.products p on p.organization_id = v.organization_id and p.id = v.product_id
    join app.categories c on c.organization_id = p.organization_id and c.id = p.category_id
    left join refunds r on r.order_item_id = i.id
    where o.organization_id = :org
      and o.ordered_at >= :starts and o.ordered_at < :ends
      and (cast(:marketplace as text) is null or o.marketplace_id = :marketplace)
)
"""

SUMS = """
    coalesce(sum(quantity * unit_selling_price) filter (where counted), 0) as gross_sales,
    coalesce(sum(refund) filter (where counted), 0) as refunds,
    coalesce(sum(quantity * unit_selling_price - refund) filter (where counted), 0) as net_sales,
    coalesce(sum((quantity * unit_selling_price - refund) * gst_rate_percent / (100 + gst_rate_percent))
             filter (where counted), 0) as gst,
    count(distinct order_id) filter (where counted) as orders,
    coalesce(sum(quantity) filter (where counted), 0) as units,
    coalesce(sum(returned_units) filter (where counted), 0) as returned_units,
    coalesce(sum(quantity) filter (where status in ('delivered', 'returned')), 0) as delivered_units,
    coalesce(sum(quantity) filter (where status = 'cancelled'), 0) as cancelled_units,
    coalesce(sum(quantity) filter (where status = 'rto'), 0) as rto_units
"""


@dataclass(frozen=True)
class Filters:
    organization_id: UUID
    start: date
    end: date  # included
    marketplace: str | None = None

    def params(self) -> dict:
        return {
            "org": self.organization_id,
            "starts": datetime.combine(self.start, time(), IST),
            "ends": datetime.combine(self.end + timedelta(days=1), time(), IST),
            "marketplace": self.marketplace,
            "top": TOP_PRODUCTS,
        }

    def previous(self) -> "Filters":
        """The period of the same length just before this one."""
        days = (self.end - self.start).days + 1
        return Filters(self.organization_id, self.start - timedelta(days=days),
                       self.start - timedelta(days=1), self.marketplace)


def money(value: Decimal) -> float:
    return float(Decimal(value).quantize(Decimal("0.01")))


def summary(row: dict) -> dict:
    """Turn summed columns into the numbers people see."""
    gross = Decimal(row["gross_sales"])
    net = Decimal(row["net_sales"])
    gst = Decimal(row["gst"])
    orders = int(row["orders"])
    delivered = int(row["delivered_units"])
    returned = int(row["returned_units"])
    return {
        "gross_sales": money(gross),
        "refunds": money(row["refunds"]),
        "net_sales": money(net),
        "gst": money(gst),
        "net_sales_excl_gst": money(net - gst),
        "orders": orders,
        "units": int(row["units"]),
        "average_order_value": money(gross / orders) if orders else None,
        "returned_units": returned,
        "delivered_units": delivered,
        "return_rate": round(returned * 100 / delivered, 1) if delivered else None,
        "cancelled_units": int(row["cancelled_units"]),
        "rto_units": int(row["rto_units"]),
    }


def grouped(session, filters: Filters, group: str) -> list[dict]:
    select, group_by = GROUPS[group]
    rows = session.execute(
        text(f"{ITEMS} select {select} {SUMS} from items {group_by}"), filters.params()
    ).mappings().all()
    return [{**{key: row[key] for key in LABELS if key in row}, **summary(row)} for row in rows]


def months_between(start: date, end: date) -> list[date]:
    month = date(start.year, start.month, 1)
    months = []
    while month <= end:
        months.append(month)
        month = date(month.year + month.month // 12, month.month % 12 + 1, 1)
    return months


def by_month(session, filters: Filters) -> list[dict]:
    """One row per month in the period, including months with no sales."""
    found = {row["month"]: row for row in grouped(session, filters, "month")}
    empty = summary({key: 0 for key in ("gross_sales", "refunds", "net_sales", "gst", "orders", "units",
                                        "returned_units", "delivered_units", "cancelled_units", "rto_units")})
    rows = []
    for month in months_between(filters.start, filters.end):
        row = found.get(month) or {"month": month, **empty}
        rows.append({**row, "month": month.strftime("%Y-%m")})
    return rows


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


def sales_report(session, filters: Filters) -> dict:
    previous = filters.previous()
    return {
        "totals": grouped(session, filters, "total")[0],
        "previous_totals": grouped(session, previous, "total")[0],
        "previous_period": {"start": previous.start.isoformat(), "end": previous.end.isoformat()},
        "by_month": by_month(session, filters),
        "by_marketplace": grouped(session, filters, "marketplace"),
        "by_category": grouped(session, filters, "category"),
        "top_products": grouped(session, filters, "product"),
    }
