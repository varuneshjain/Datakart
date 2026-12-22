"""Check the dashboard's sales numbers against an independent Pandas calculation.

    .venv\\Scripts\\python.exe -m scripts.cross_check_sales "Business name"

The business must hold the demo data. The SQL report is run exactly as the
backend runs it (limited login, as the business owner). Pandas recalculates
everything from the CSV files in data/synthetic. Every number must match.
"""

import argparse
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from app.analytics.sales import TOP_PRODUCTS, Filters, months_between, sales_report
from scripts.admin_database import APP_ROLE, get_admin_engine

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "synthetic"
MONEY = ("gross_sales", "refunds", "net_sales", "gst", "net_sales_excl_gst", "average_order_value")
COUNTS = ("orders", "units", "returned_units", "delivered_units", "cancelled_units", "rto_units")

failures = 0
compared = 0


def load_items() -> pd.DataFrame:
    def read(name: str) -> pd.DataFrame:
        return pd.read_csv(DATA_DIR / f"{name}.csv", dtype=str, keep_default_na=False)

    orders = read("orders")
    items = read("order_items")
    variants = read("product_variants")
    products = read("products")
    categories = read("categories").rename(columns={"name": "category"})
    returns = read("returns")

    for column in ("quantity",):
        items[column] = items[column].astype(int)
    for column in ("unit_selling_price", "gst_rate_percent"):
        items[column] = items[column].astype(float)
    returns["quantity"] = returns["quantity"].astype(int)
    returns["refund_amount"] = returns["refund_amount"].astype(float)

    # Indian time is UTC + 5:30 all year.
    ordered_utc = pd.to_datetime(orders["ordered_at"], utc=True)
    orders["order_day"] = (ordered_utc + pd.Timedelta(hours=5, minutes=30)).dt.date

    back = returns.groupby("item_id").agg(returned_units=("quantity", "sum"), refund=("refund_amount", "sum"))
    df = (
        items.merge(orders[["order_id", "marketplace_id", "order_day"]], on="order_id")
        .merge(variants[["variant_id", "product_id"]], on="variant_id")
        .merge(products[["product_id", "category_id", "style_code", "name"]], on="product_id")
        .merge(categories[["category_id", "category"]], on="category_id")
        .merge(back, left_on="item_id", right_index=True, how="left")
    )
    df["returned_units"] = df["returned_units"].fillna(0).astype(int)
    df["refund"] = df["refund"].fillna(0.0)
    return df


def summarise(df: pd.DataFrame) -> dict:
    sold = df[~df["status"].isin(["cancelled", "rto"])]
    value = sold["quantity"] * sold["unit_selling_price"]
    gross = value.sum()
    refunds = sold["refund"].sum()
    gst = ((value - sold["refund"]) * sold["gst_rate_percent"] / (100 + sold["gst_rate_percent"])).sum()
    orders = sold["order_id"].nunique()
    delivered = int(df.loc[df["status"].isin(["delivered", "returned"]), "quantity"].sum())
    returned = int(sold["returned_units"].sum())
    return {
        "gross_sales": gross,
        "refunds": refunds,
        "net_sales": gross - refunds,
        "gst": gst,
        "net_sales_excl_gst": gross - refunds - gst,
        "average_order_value": gross / orders if orders else None,
        "orders": orders,
        "units": int(sold["quantity"].sum()),
        "returned_units": returned,
        "delivered_units": delivered,
        "cancelled_units": int(df.loc[df["status"] == "cancelled", "quantity"].sum()),
        "rto_units": int(df.loc[df["status"] == "rto", "quantity"].sum()),
        "return_rate": round(returned * 100 / delivered, 1) if delivered else None,
    }


def same(expected: dict, actual: dict) -> list[str]:
    global compared
    wrong = []
    for key in (*MONEY, *COUNTS, "return_rate"):
        a, b = expected[key], actual[key]
        compared += 1
        if a is None or b is None:
            ok = a is None and b is None
        elif key in MONEY:
            ok = abs(a - b) <= 0.011
        elif key == "return_rate":
            ok = abs(a - b) <= 0.051
        else:
            ok = a == b
        if not ok:
            wrong.append(f"{key}: Pandas {a}, SQL {b}")
    return wrong


def compare(name: str, pairs: list[tuple[str, dict, dict | None]], extra: set | None = None) -> None:
    global failures
    problems = [f"{key}: in SQL but not in Pandas" for key in sorted(extra or ())]
    for label, expected, actual in pairs:
        if actual is None:
            problems.append(f"{label}: missing in SQL")
            continue
        problems += [f"{label} {p}" for p in same(expected, actual)]
    print(f"{'PASS' if not problems else 'FAIL'}  {name} ({len(pairs)} rows)")
    for problem in problems[:10]:
        print("      ", problem)
    failures += bool(problems)


def check_case(session, organization_id, df: pd.DataFrame, name: str, start: date, end: date,
               marketplace: str | None = None) -> None:
    report = sales_report(session, Filters(organization_id, start, end, marketplace))
    part = df[(df["order_day"] >= start) & (df["order_day"] <= end)]
    if marketplace:
        part = part[part["marketplace_id"] == marketplace]
    if part.empty:
        raise SystemExit(f"{name}: the demo data has no orders in this period. Check the CSV files.")

    compare(f"{name}: totals", [("total", summarise(part), report["totals"])])

    sql_months = {row["month"]: row for row in report["by_month"]}
    pairs = []
    for month in months_between(start, end):
        rows = part[pd.to_datetime(part["order_day"]).dt.strftime("%Y-%m") == month.strftime("%Y-%m")]
        pairs.append((month.strftime("%Y-%m"), summarise(rows), sql_months.get(month.strftime("%Y-%m"))))
    compare(f"{name}: by month", pairs)

    sql = {row["marketplace_id"]: row for row in report["by_marketplace"]}
    pairs = [(key, summarise(rows), sql.get(key)) for key, rows in part.groupby("marketplace_id")]
    compare(f"{name}: by marketplace", pairs, set(sql) - {key for key, _, _ in pairs})

    sql = {row["category"]: row for row in report["by_category"]}
    pairs = [(key, summarise(rows), sql.get(key)) for key, rows in part.groupby("category")]
    compare(f"{name}: by category", pairs, set(sql) - {key for key, _, _ in pairs})

    by_product = sorted(
        ((key, summarise(rows)) for key, rows in part.groupby("style_code")),
        key=lambda item: (-round(item[1]["net_sales"], 2), item[0]),
    )[:TOP_PRODUCTS]
    sql_order = [row["style_code"] for row in report["top_products"]]
    order_ok = sql_order == [key for key, _ in by_product]
    print(f"{'PASS' if order_ok else 'FAIL'}  {name}: top {TOP_PRODUCTS} products are the same, in the same order")
    global failures
    failures += not order_ok
    sql = {row["style_code"]: row for row in report["top_products"]}
    compare(f"{name}: top products", [(key, numbers, sql.get(key)) for key, numbers in by_product])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("business", help="Name of the business that holds the demo data")
    business = parser.parse_args().business

    df = load_items()
    first, last = min(df["order_day"]), max(df["order_day"])
    with get_admin_engine().connect() as connection:
        transaction = connection.begin()
        try:
            found = connection.execute(
                text("select id from app.organizations where name = :name"), {"name": business}
            ).scalars().all()
            if len(found) != 1:
                raise SystemExit(f"Found {len(found)} businesses named {business!r}. Expected exactly 1.")
            organization_id = found[0]
            owner = connection.execute(
                text("select user_id from app.organization_members "
                     "where organization_id = :org and role = 'owner' limit 1"),
                {"org": organization_id},
            ).scalar_one()
            demo_orders = connection.execute(
                text("select count(*) from app.orders where organization_id = :org and data_source = 'synthetic'"),
                {"org": organization_id},
            ).scalar_one()
            if demo_orders != df["order_id"].nunique():
                raise SystemExit(
                    f"This business has {demo_orders} demo orders, the CSV files have "
                    f"{df['order_id'].nunique()}. Load the demo data again with --replace."
                )

            # Run the report exactly as the backend does.
            connection.execute(text(f"set local role {APP_ROLE}"))
            connection.execute(text("select set_config('app.user_id', :id, true)"), {"id": str(owner)})

            check_case(connection, organization_id, df, "Whole demo period", first, last)
            check_case(connection, organization_id, df, "Last 90 days", last - timedelta(days=89), last)
            month_end = date(last.year, last.month, 1) - timedelta(days=1)
            check_case(connection, organization_id, df, "One month, Myntra only",
                       date(month_end.year, month_end.month, 1), month_end, "myntra")
            check_case(connection, organization_id, df, "Blinkit purchase orders",
                       first, last, "blinkit")
        finally:
            transaction.rollback()

    print(f"\nCompared {compared:,} numbers.")
    if failures:
        raise SystemExit(f"{failures} check(s) failed. Do not trust the dashboard until this is fixed.")
    print("All checks passed. SQL and Pandas agree.")


if __name__ == "__main__":
    main()
