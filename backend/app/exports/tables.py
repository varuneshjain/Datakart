"""What each export contains: the same rows the page shows, as columns.

Column kinds:
    text     words
    int      whole numbers
    number   numbers with decimals
    money    rupees, two decimals
    percent  a percentage number, as the page shows it (50.6 means 50.6%)
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    kind: str = "text"
    pdf: bool = True  # PDF pages are narrow, so only the main columns go in


@dataclass
class Table:
    title: str
    columns: list[Column]
    rows: list[dict]
    notes: list[str] = field(default_factory=list)


# Where the stock settings in an export came from: (source, changed for this view).
SETTINGS_SOURCE = {
    ("saved", False): "the business's saved settings",
    ("default", False): "default settings, none saved",
    ("saved", True): "changed on the page, not the saved settings",
    ("default", True): "changed on the page, not saved",
}


def share(value):
    """A 0 to 1 share as a percentage number, rounded like the page."""
    return None if value is None else round(value * 100, 1)


def products(report: dict) -> Table:
    columns = [
        Column("style_code", "Product code"), Column("product_name", "Product"), Column("category", "Category"),
        Column("score", "Score", "number"), Column("net_sales", "Net sales (₹)", "money"),
        Column("growth", "Growth (%)", "percent"), Column("gross_profit", "Gross profit (₹)", "money", pdf=False),
        Column("gross_margin", "Gross margin (%)", "percent"), Column("units_sold", "Units sold", "int"),
        Column("return_rate", "Return rate (%)", "percent"), Column("rto_rate", "RTO rate (%)", "percent", pdf=False),
        Column("stock_units", "Stock (units)", "int", pdf=False), Column("days_of_cover", "Days of stock", "int"),
    ]
    weights = report["weights"]
    return Table("Products", columns, report["products"], [
        "Score weights: " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in weights.items()) + ".",
        "Net sales: revenue minus returns, RTO and GST. Growth compares with the period before.",
    ])


def pricing(report: dict) -> Table:
    rows = [{**p,
             "headroom_pct": share(p["headroom"]), "discount_pct": share(p["discount"]),
             "max_discount_pct": share(p["max_discount"]), "margin_pct": share(p["margin"]),
             "status_text": p["status"].replace("_", " ")}
            for p in report["products"]]
    columns = [
        Column("style_code", "Product code"), Column("product_name", "Product"), Column("category", "Category", pdf=False),
        Column("status_text", "Status"), Column("units", "Units", "int"),
        Column("average_price", "Average price (₹)", "money"), Column("list_price", "MRP (₹)", "money", pdf=False),
        Column("break_even_price", "Break-even (₹)", "money"), Column("headroom_pct", "Room to cut (%)", "percent"),
        Column("discount_pct", "Discount now (%)", "percent"),
        Column("max_discount_pct", "Largest discount (%)", "percent", pdf=False),
        Column("margin_pct", "Margin (%)", "percent"), Column("profit_per_unit", "Profit a unit (₹)", "money"),
    ]
    return Table("Pricing", columns, rows, [
        "Profit is before advertising and other costs not tied to an order item.",
        "Break-even: the price at which each unit's profit is zero, with returns, RTO, GST and commission "
        "as the same share of the price.",
    ])


def stock(report: dict) -> Table:
    data = report["inventory"]
    rows = [{**p, "status_text": p["status"].replace("_", " "),
             "variants_out_text": ", ".join(p["variants_out"])} for p in data["products"]]
    columns = [
        Column("style_code", "Product code"), Column("product_name", "Product"), Column("status_text", "Status"),
        Column("on_hand", "On hand", "int"), Column("daily_demand", "Expected a day", "number"),
        Column("days_of_cover", "Days of stock", "number"), Column("safety_stock", "Safety stock", "int", pdf=False),
        Column("reorder_point", "Reorder point", "int"), Column("suggested_order", "Suggested order", "int"),
        Column("excess_units", "Extra units", "int"), Column("excess_value", "Extra stock value (₹)", "money", pdf=False),
        Column("variants_out_text", "Sold-out sizes", pdf=False),
    ]
    s = data["settings"]
    return Table("Stock and reorder", columns, rows, [
        f"Lead time {s['lead_time_days']:g} ± {s['lead_time_sd_days']:g} days, service level "
        f"{s['service_level']:g}%, overstock after {s['overstock_days']} days of stock "
        f"({SETTINGS_SOURCE[(s.get('source', 'default'), bool(s.get('changed_here')))]}).",
        "Reorder point = expected a day × lead time + safety stock.",
    ])


def customers(report: dict) -> Table:
    columns = [
        Column("customer", "Customer"), Column("marketplace_id", "Marketplace"), Column("city", "City", pdf=False),
        Column("state", "State"), Column("segment", "Segment"), Column("recency_days", "Days since last order", "int"),
        Column("orders_365", "Orders, last 365 days", "int"), Column("net_sales_365", "Net sales, last 365 days (₹)", "money"),
        Column("r", "R", "int", pdf=False), Column("f", "F", "int", pdf=False), Column("m", "M", "int", pdf=False),
    ]
    return Table("Customers", columns, report["customers"], [
        f"Segments on {report['reference_day']}, from recency, frequency and spend (RFM).",
        "Customers are marketplace customer IDs; names and contact details are never stored.",
    ])


def advice(report: dict) -> Table:
    data = report["recommendations"]
    rows = [{"kind": r["kind"].replace("_", " "), "title": r["title"], "confidence": r["confidence"],
             "reason": r["reason"], "impact": r["impact"], "action": r["action"],
             "warning": " ".join(r["conflicts"])} for r in data["open"]]
    columns = [
        Column("kind", "Kind"), Column("title", "Advice"), Column("confidence", "Confidence"),
        Column("reason", "Reason", pdf=False), Column("impact", "Expected impact"),
        Column("action", "Suggested action"), Column("warning", "Warning", pdf=False),
    ]
    return Table("Advice", columns, rows, [
        "Open advice only, as on the Advice page. Nothing was carried out automatically.",
    ])


BUILDERS = {"products": products, "pricing": pricing, "stock": stock, "customers": customers, "advice": advice}
