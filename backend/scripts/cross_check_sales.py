"""Check the dashboard's numbers against an independent Pandas calculation.

    .venv\\Scripts\\python.exe -m scripts.cross_check_sales "Business name"

1. The worked example from docs/IMPLEMENTATION_PLAN.md (section 6) is added to a
   temporary business, and the SQL must give exactly the plan's figures.
2. The business must hold the demo data. The SQL report is run exactly as the
   backend runs it (limited login, as the business owner). Pandas recalculates
   everything from the CSV files in data/synthetic. Every number must match.

Nothing is saved: everything happens inside one transaction that is undone.
"""

import argparse
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pandas as pd
from sqlalchemy import text

from app.analytics.products import (
    DEFAULT_WEIGHTS, MIN_DELIVERED_FOR_RETURNS, MIN_UNITS_FOR_MARGIN, SLOW_COVER_DAYS, category_report, product_detail,
    product_report)
from app.analytics.customers import STABLE_ENOUGH, segment_report
from app.analytics.sales import RETURN_WINDOW_DAYS, TOP_PRODUCTS, Filters, months_between, sales_report
from scripts.admin_database import APP_ROLE, get_admin_engine

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "synthetic"
MONEY = ("total_revenue", "returns_value", "rto_value", "gst", "net_sales", "product_cost", "gross_profit",
         "expenses", "net_profit", "average_order_value")
COUNTS = ("total_orders", "cancelled_orders", "units_sold", "returned_units", "delivered_units",
          "shipped_units", "rto_units", "cancelled_units")
RATES = ("gross_margin", "profit_margin", "cost_coverage", "cancellation_rate", "return_rate", "rto_rate")

failures = 0
compared = 0


def report(name: str, problems: list[str]) -> None:
    global failures
    print(f"{'PASS' if not problems else 'FAIL'}  {name}")
    for problem in problems[:10]:
        print("      ", problem)
    failures += bool(problems)


# ---------------------------------------------------------------- worked example

def check_worked_example(connection) -> None:
    """Section 6 of the plan: one ₹1,499 item sold for ₹1,199 with known costs."""
    user = uuid4()
    day = date(2026, 3, 10)
    connection.execute(text("reset role"))
    connection.execute(text("insert into auth.users (id) values (:id)"), {"id": user})
    connection.execute(text(f"set local role {APP_ROLE}"))
    connection.execute(text("select set_config('app.user_id', :id, true)"), {"id": str(user)})
    connection.execute(text("insert into app.profiles (id, full_name) values (:id, 'Worked example')"), {"id": user})
    org = connection.execute(text("select app.create_organization('Worked example')")).scalar_one()

    def one(sql: str, **params):
        return connection.execute(text(sql), {"org": org, **params}).scalar_one()

    category = one("insert into app.categories (organization_id, name) values (:org, 'Kurtas') returning id")
    product = one("insert into app.products (organization_id, category_id, style_code, name, data_source) "
                  "values (:org, :c, 'WE-1', 'Worked example kurta', 'csv_import') returning id", c=category)
    variant = one("insert into app.product_variants (organization_id, product_id, sku, size, colour, mrp, "
                  "data_source) values (:org, :p, 'WE-1-M', 'M', 'Blue', 1499, 'csv_import') returning id",
                  p=product)
    one("insert into app.variant_costs (organization_id, variant_id, unit_cost, effective_from) "
        "values (:org, :v, 450, '2025-01-01') returning id", v=variant)
    order = one("insert into app.orders (organization_id, marketplace_id, external_order_id, order_type, "
                "ordered_at, data_source) values (:org, 'myntra', 'WE-ORDER-1', 'consumer', :at, 'csv_import') "
                "returning id", at=datetime(2026, 3, 10, 12, 0, tzinfo=timezone(timedelta(hours=5, minutes=30))))
    item = one("insert into app.order_items (organization_id, order_id, variant_id, quantity, mrp, "
               "unit_selling_price, gst_rate_percent, status, shipped_at, delivered_at) values "
               "(:org, :o, :v, 1, 1499, 1199, 5, 'delivered', now(), now()) returning id", o=order, v=variant)
    for kind, amount in (("commission", 203.83), ("shipping", 70.00), ("platform_fee", 15.00)):
        one("insert into app.expenses (organization_id, expense_type, amount, incurred_on, marketplace_id, "
            "order_item_id, data_source) values (:org, :k, :a, :d, 'myntra', :i, 'csv_import') returning id",
            k=kind, a=amount, d=day, i=item)

    totals = sales_report(connection, Filters(org, day, day))["totals"]
    expected = {"total_revenue": 1199.00, "gst": 57.10, "net_sales": 1141.90, "gross_profit": 691.90,
                "expenses": 288.83, "net_profit": 403.07, "profit_margin": 35.3}
    problems = [f"{key}: plan says {value}, SQL gives {totals[key]}"
                for key, value in expected.items() if totals[key] != value]
    report("Worked example from the plan (net sales 1,141.90, net profit 403.07, margin 35.3%)", problems)


# ---------------------------------------------------------------- demo data in Pandas

def read(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / f"{name}.csv", dtype=str, keep_default_na=False)


def with_cost(frame: pd.DataFrame, day_column: str, costs: pd.DataFrame) -> pd.DataFrame:
    """Add the unit cost that was in force on each row's day."""
    frame = frame.assign(_day=pd.to_datetime(frame[day_column]).astype("datetime64[us]")).sort_values("_day")
    joined = pd.merge_asof(frame, costs, left_on="_day", right_on="effective_from", by="variant_id",
                           direction="backward")
    return joined.drop(columns=["_day", "effective_from"])


def load() -> dict:
    orders = read("orders")
    items = read("order_items")
    variants = read("product_variants")
    products = read("products")
    categories = read("categories").rename(columns={"name": "category"})
    returns = read("returns")
    costs = read("variant_costs")
    expenses = read("expenses")
    snapshots = read("inventory_snapshots")

    items["quantity"] = items["quantity"].astype(int)
    for column in ("unit_selling_price", "gst_rate_percent"):
        items[column] = items[column].astype(float)
    returns["quantity"] = returns["quantity"].astype(int)
    returns["refund_amount"] = returns["refund_amount"].astype(float)
    costs["unit_cost"] = costs["unit_cost"].astype(float)
    costs["effective_from"] = pd.to_datetime(costs["effective_from"]).astype("datetime64[us]")
    costs = costs.sort_values("effective_from")[["variant_id", "effective_from", "unit_cost"]]
    expenses["amount"] = expenses["amount"].astype(float)
    expenses["incurred_on"] = pd.to_datetime(expenses["incurred_on"]).dt.date
    snapshots["on_hand"] = snapshots["on_hand"].astype(int)

    # Indian time is UTC + 5:30 all year.
    orders["order_day"] = (pd.to_datetime(orders["ordered_at"], utc=True)
                           + pd.Timedelta(hours=5, minutes=30)).dt.date

    back = returns.groupby("item_id").agg(returned_units=("quantity", "sum"), refund=("refund_amount", "sum"))
    item_costs = expenses[expenses["order_item_id"] != ""].groupby("order_item_id")["amount"].sum()
    df = (
        items.merge(orders[["order_id", "marketplace_id", "order_type", "order_day"]], on="order_id")
        .merge(variants[["variant_id", "product_id"]], on="variant_id")
        .merge(products[["product_id", "category_id", "style_code", "name"]], on="product_id")
        .merge(categories[["category_id", "category"]], on="category_id")
        .merge(back, left_on="item_id", right_index=True, how="left")
        .merge(item_costs.rename("item_expense"), left_on="item_id", right_index=True, how="left")
    )
    df["returned_units"] = df["returned_units"].fillna(0).astype(int)
    df["refund"] = df["refund"].fillna(0.0)
    df["item_expense"] = df["item_expense"].fillna(0.0)
    df = with_cost(df, "order_day", costs)

    linked = expenses[expenses["order_item_id"] != ""].merge(
        df[["item_id", "order_day", "marketplace_id"]].rename(columns={"marketplace_id": "order_marketplace"}),
        left_on="order_item_id", right_on="item_id")
    snapshots = with_cost(snapshots.assign(day=pd.to_datetime(snapshots["snapshot_date"]).dt.date),
                          "day", costs)
    snapshots = snapshots.merge(variants[["variant_id", "product_id"]], on="variant_id") \
        .merge(products[["product_id", "style_code"]], on="product_id")
    catalogue = products.merge(categories[["category_id", "category"]], on="category_id")[["style_code", "category"]]
    return {"items": df, "expenses": expenses, "linked": linked, "snapshots": snapshots, "catalogue": catalogue}


def summarise(df: pd.DataFrame, other: float | None) -> dict:
    value = df["quantity"] * df["unit_selling_price"]
    counted = ~df["status"].isin(["cancelled", "rto"])
    gst_all = (value - df["refund"]) * df["gst_rate_percent"] / (100 + df["gst_rate_percent"])
    total_revenue = value[df["status"] != "cancelled"].sum()
    returns_value = df.loc[counted, "refund"].sum()
    rto_value = value[df["status"] == "rto"].sum()
    gst = gst_all[counted].sum()
    net_sales = total_revenue - returns_value - rto_value - gst
    costed = counted & df["unit_cost"].notna()
    product_cost = ((df["quantity"] - df["returned_units"]) * df["unit_cost"])[costed].sum()
    costed_net = (value - df["refund"] - gst_all)[costed].sum()
    gross_profit = costed_net - product_cost
    expenses = None if other is None else df["item_expense"].sum() + other
    net_profit = None if expenses is None else gross_profit - expenses

    consumer = df[df["order_type"] == "consumer"]
    kept = consumer[consumer["status"] != "cancelled"]
    consumer_orders = consumer["order_id"].nunique()
    kept_orders = kept["order_id"].nunique()
    delivered = int(df.loc[df["status"].isin(["delivered", "returned"]), "quantity"].sum())
    shipped = int(df.loc[df["status"].isin(["shipped", "delivered", "returned", "rto"]), "quantity"].sum())
    returned = int(df.loc[counted, "returned_units"].sum())
    rto_units = int(df.loc[df["status"] == "rto", "quantity"].sum())

    def pct(part, whole):
        return round(part * 100 / whole, 1) if whole else None

    return {
        "total_revenue": total_revenue, "returns_value": returns_value, "rto_value": rto_value, "gst": gst,
        "net_sales": net_sales, "product_cost": product_cost, "gross_profit": gross_profit,
        "gross_margin": pct(gross_profit, net_sales), "expenses": expenses, "net_profit": net_profit,
        "profit_margin": None if net_profit is None else pct(net_profit, net_sales),
        "cost_coverage": pct(costed_net, net_sales),
        "total_orders": df["order_id"].nunique(),
        "cancelled_orders": consumer_orders - kept_orders,
        "cancellation_rate": pct(consumer_orders - kept_orders, consumer_orders),
        "units_sold": int((df["quantity"] - df["returned_units"])[counted].sum()),
        "average_order_value": ((kept["quantity"] * kept["unit_selling_price"]).sum() / kept_orders
                                if kept_orders else None),
        "returned_units": returned, "delivered_units": delivered, "return_rate": pct(returned, delivered),
        "shipped_units": shipped, "rto_units": rto_units, "rto_rate": pct(rto_units, shipped),
        "cancelled_units": int(df.loc[df["status"] == "cancelled", "quantity"].sum()),
    }


def differences(expected: dict, actual: dict | None) -> list[str]:
    global compared
    if actual is None:
        return ["missing in SQL"]
    wrong = []
    for key in (*MONEY, *COUNTS, *RATES):
        a, b = expected[key], actual[key]
        compared += 1
        if a is None or b is None:
            ok = a is None and b is None
        elif key in MONEY:
            ok = abs(a - b) <= 0.011
        elif key in RATES:
            ok = abs(a - b) <= 0.051
        else:
            ok = a == b
        if not ok:
            wrong.append(f"{key}: Pandas {a}, SQL {b}")
    return wrong


def check_case(connection, organization_id, data: dict, name: str, start: date, end: date, as_of: date,
               marketplace: str | None = None) -> None:
    global compared
    sql = sales_report(connection, Filters(organization_id, start, end, marketplace), as_of=as_of)
    df = data["items"]

    def part(first: date, last: date) -> pd.DataFrame:
        rows = df[(df["order_day"] >= first) & (df["order_day"] <= last)]
        return rows[rows["marketplace_id"] == marketplace] if marketplace else rows

    def costs_between(first: date, last: date) -> pd.DataFrame:
        rows = data["expenses"][data["expenses"]["order_item_id"] == ""]
        rows = rows[(rows["incurred_on"] >= first) & (rows["incurred_on"] <= last)]
        return rows[rows["marketplace_id"] == marketplace] if marketplace else rows

    unlinked = costs_between(start, end)
    now = part(start, end)
    if now.empty:
        raise SystemExit(f"{name}: the demo data has no orders in this period. Check the CSV files.")

    # Totals, including what only the totals have.
    expected = summarise(now, unlinked["amount"].sum())
    problems = differences(expected, sql["totals"])
    days = (end - start).days + 1
    before_start, before_end = start - timedelta(days=days), start - timedelta(days=1)
    before = part(before_start, before_end)
    if not before.empty:
        earlier = summarise(before, costs_between(before_start, before_end)["amount"].sum())
        problems += [f"previous period {p}" for p in differences(earlier, sql["previous_totals"])]
        growth = round((expected["net_sales"] / earlier["net_sales"] - 1) * 100, 1)
        compared += 1
        if abs(growth - sql["totals"]["sales_growth"]) > 0.051:
            problems.append(f"sales_growth: Pandas {growth}, SQL {sql['totals']['sales_growth']}")

    linked = data["linked"][(data["linked"]["order_day"] >= start) & (data["linked"]["order_day"] <= end)]
    if marketplace:
        linked = linked[linked["order_marketplace"] == marketplace]
    by_type = pd.concat([linked[["expense_type", "amount"]], unlinked[["expense_type", "amount"]]]) \
        .groupby("expense_type")["amount"].sum()
    for kind, amount in by_type.items():
        compared += 1
        if abs(amount - sql["totals"]["expenses_by_type"].get(kind, -1)) > 0.011:
            problems.append(f"{kind} costs: Pandas {amount:.2f}, SQL {sql['totals']['expenses_by_type'].get(kind)}")

    if marketplace is None:
        snaps = data["snapshots"]
        snaps = snaps[(snaps["day"] >= start) & (snaps["day"] <= end)]
        daily = (snaps["on_hand"] * snaps["unit_cost"]).groupby(snaps["day"]).sum()
        turnover = round(expected["product_cost"] / daily.mean() * 365 / days, 1)
        compared += 1
        if turnover != sql["totals"]["inventory_turnover"]:
            problems.append(f"inventory_turnover: Pandas {turnover}, SQL {sql['totals']['inventory_turnover']}")

    open_from = as_of - timedelta(days=RETURN_WINDOW_DAYS)
    compared += 1
    if sql["provisional"] != (end > open_from):
        problems.append("provisional flag is wrong")
    report(f"{name}: totals, costs by type, growth, stock turnover", problems)

    # By month: costs not tied to an item count in the month they were incurred.
    problems = []
    sql_months = {row["month"]: row for row in sql["by_month"]}
    for month in months_between(start, end):
        label = month.strftime("%Y-%m")
        rows = now[pd.to_datetime(now["order_day"]).dt.strftime("%Y-%m") == label]
        other = unlinked.loc[pd.to_datetime(unlinked["incurred_on"]).dt.strftime("%Y-%m") == label, "amount"].sum()
        problems += [f"{label} {p}" for p in differences(summarise(rows, other), sql_months.get(label))]
    report(f"{name}: by month ({len(sql_months)} months)", problems)

    problems = []
    sql_markets = {row["marketplace_id"]: row for row in sql["by_marketplace"]}
    for key, rows in now.groupby("marketplace_id"):
        other = unlinked.loc[unlinked["marketplace_id"] == key, "amount"].sum()
        problems += [f"{key} {p}" for p in differences(summarise(rows, other), sql_markets.get(key))]
    problems += [f"{key}: in SQL but not in Pandas" for key in set(sql_markets) - set(now["marketplace_id"])]
    report(f"{name}: by marketplace ({len(sql_markets)} marketplaces)", problems)

    problems = []
    sql_categories = {row["category"]: row for row in sql["by_category"]}
    for key, rows in now.groupby("category"):
        problems += [f"{key} {p}" for p in differences(summarise(rows, None), sql_categories.get(key))]
    problems += [f"{key}: in SQL but not in Pandas" for key in set(sql_categories) - set(now["category"])]
    report(f"{name}: by category ({len(sql_categories)} categories)", problems)

    ranked = sorted(((key, summarise(rows, None)) for key, rows in now.groupby("style_code")),
                    key=lambda item: (-round(item[1]["net_sales"], 2), item[0]))[:TOP_PRODUCTS]
    sql_products = {row["style_code"]: row for row in sql["top_products"]}
    problems = []
    if [row["style_code"] for row in sql["top_products"]] != [key for key, _ in ranked]:
        problems.append("the top products are not the same, or not in the same order")
    for key, numbers in ranked:
        problems += [f"{key} {p}" for p in differences(numbers, sql_products.get(key))]
    report(f"{name}: top {TOP_PRODUCTS} products", problems)


def pandas_percentiles(values: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """Percent rank 0-100, ties averaged, done the Pandas way."""
    if len(values) == 1:
        return pd.Series(100.0, index=values.index)
    pct = (values.rank(method="average") - 1) / (len(values) - 1) * 100
    return pct if higher_is_better else 100 - pct


def check_products(connection, organization_id, data: dict, name: str, start: date, end: date) -> None:
    """Products and categories: numbers, growth, stock, score, lists, and that they add up to the overview."""
    global compared
    filters = Filters(organization_id, start, end)
    sql = product_report(connection, filters, DEFAULT_WEIGHTS)
    cats = category_report(connection, filters)
    overview = sales_report(connection, filters)["totals"]
    df = data["items"]
    days = (end - start).days + 1
    now = df[(df["order_day"] >= start) & (df["order_day"] <= end)]
    before = df[(df["order_day"] >= start - timedelta(days=days)) & (df["order_day"] <= start - timedelta(days=1))]

    problems = []
    compared += 2
    for label, rows in (("products", sql["products"]), ("categories", cats["categories"])):
        total = sum(row["net_sales"] for row in rows)
        if abs(total - overview["net_sales"]) > 1:
            problems.append(f"{label} add up to {total:.2f}, the overview says {overview['net_sales']:.2f}")
    report(f"{name}: products and categories add up to the overview net sales", problems)

    # Every product of the catalogue, with its numbers, growth and stock.
    snaps = data["snapshots"]
    stock_day = snaps.loc[snaps["day"] <= end, "day"].max()
    stock = snaps[snaps["day"] == stock_day].groupby("style_code")["on_hand"].sum()
    sql_products = {row["style_code"]: row for row in sql["products"]}
    expected = {}
    problems = []
    if len(sql_products) != len(data["catalogue"]):
        problems.append(f"SQL lists {len(sql_products)} products, the catalogue has {len(data['catalogue'])}")
    for code in data["catalogue"]["style_code"]:
        numbers = summarise(now[now["style_code"] == code], None)
        earlier = summarise(before[before["style_code"] == code], None)["net_sales"]
        numbers["growth"] = round((numbers["net_sales"] / earlier - 1) * 100, 1) if earlier > 0 else None
        units = int(stock.get(code, 0))
        daily = numbers["units_sold"] / days
        numbers["days_of_cover"] = round(units / daily) if daily > 0 else None
        expected[code] = numbers
        got = sql_products.get(code)
        problems += [f"{code} {p}" for p in differences(numbers, got)]
        if got:
            compared += 3
            if numbers["growth"] != got["growth"] and not (
                    numbers["growth"] is not None and got["growth"] is not None
                    and abs(numbers["growth"] - got["growth"]) <= 0.051):
                problems.append(f"{code} growth: Pandas {numbers['growth']}, SQL {got['growth']}")
            if units != got["stock_units"]:
                problems.append(f"{code} stock: Pandas {units}, SQL {got['stock_units']}")
            if numbers["days_of_cover"] != got["days_of_cover"]:
                problems.append(f"{code} days of cover: Pandas {numbers['days_of_cover']}, SQL {got['days_of_cover']}")
    report(f"{name}: all {len(expected)} products (numbers, growth, stock, days of cover)", problems)

    # Score: weighted percentiles, parts without a value left out.
    frame = pd.DataFrame.from_dict(expected, orient="index")
    sold = frame[frame["total_orders"] > 0]
    parts = {
        "net_sales": pandas_percentiles(sold["net_sales"]),
        "gross_margin": pandas_percentiles(sold["gross_margin"].dropna().astype(float)),
        "growth": pandas_percentiles(sold["growth"].dropna().astype(float)),
        "return_rate": pandas_percentiles(sold["return_rate"].dropna().astype(float), higher_is_better=False),
    }
    problems = []
    for code in frame.index:
        got = sql_products[code]["score"]
        if code not in sold.index:
            want = None
        else:
            used = {k: w for k, w in DEFAULT_WEIGHTS.items() if w > 0 and code in parts[k].index}
            want = round(sum(parts[k][code] * w for k, w in used.items()) / sum(used.values()), 1)
        compared += 1
        if (want is None) != (got is None) or (want is not None and abs(want - got) > 0.051):
            problems.append(f"{code} score: Pandas {want}, SQL {got}")
    report(f"{name}: product score for every product", problems)

    # The four lists.
    def ranked(rows: pd.DataFrame, column: str) -> list[str]:
        rows = rows.assign(_key=-rows[column].astype(float).round(2), _code=rows.index)
        return list(rows.sort_values(["_key", "_code"]).index[:10])

    want_lists = {
        "best_sellers": ranked(frame[frame["net_sales"] > 0.005], "net_sales"),
        "high_margin": ranked(frame[(frame["units_sold"] >= MIN_UNITS_FOR_MARGIN) & frame["gross_margin"].notna()],
                              "gross_margin"),
        "high_return": ranked(frame[(frame["delivered_units"] >= MIN_DELIVERED_FOR_RETURNS)
                                    & frame["return_rate"].notna()], "return_rate"),
    }
    frame["stock_units"] = [int(stock.get(code, 0)) for code in frame.index]
    slow = frame[(frame["stock_units"] > 0) & ((frame["units_sold"] == 0)
                                               | (frame["days_of_cover"].astype(float) > SLOW_COVER_DAYS))]
    slow = slow.assign(_sold=slow["units_sold"] > 0, _cover=-slow["days_of_cover"].astype(float).fillna(0),
                       _stock=-slow["stock_units"], _code=slow.index)
    want_lists["slow_movers"] = list(slow.sort_values(["_sold", "_cover", "_stock", "_code"]).index[:10])
    problems = [f"{key}: Pandas {want}, SQL {sql['lists'][key]}" for key, want in want_lists.items()
                if want != sql["lists"][key]]
    compared += 4
    report(f"{name}: best sellers, slow movers, high margin and high return lists", problems)

    # Categories: numbers, growth, share and the month-by-category trend.
    problems = []
    sql_cats = {row["category"]: row for row in cats["categories"]}
    total = summarise(now, None)["net_sales"]
    for category, rows in now.groupby("category"):
        numbers = summarise(rows, None)
        earlier = summarise(before[before["category"] == category], None)["net_sales"]
        got = sql_cats.get(category)
        problems += [f"{category} {p}" for p in differences(numbers, got)]
        if got:
            compared += 2
            want_growth = round((numbers["net_sales"] / earlier - 1) * 100, 1) if earlier > 0 else None
            if (want_growth is None) != (got["growth"] is None) or (
                    want_growth is not None and abs(want_growth - got["growth"]) > 0.051):
                problems.append(f"{category} growth: Pandas {want_growth}, SQL {got['growth']}")
            if abs(round(numbers["net_sales"] * 100 / total, 1) - got["share_of_net_sales"]) > 0.051:
                problems.append(f"{category} share of net sales is wrong")
    for row in cats["trend"]:
        rows = now[pd.to_datetime(now["order_day"]).dt.strftime("%Y-%m") == row["month"]]
        for category, value in row["net_sales"].items():
            compared += 1
            want = summarise(rows[rows["category"] == category], None)["net_sales"]
            if abs(want - value) > 0.011:
                problems.append(f"{row['month']} {category}: Pandas {want:.2f}, SQL {value}")
    report(f"{name}: categories and their monthly trend", problems)


def check_product_detail(connection, organization_id, data: dict, name: str, start: date, end: date,
                         style_code: str, marketplace: str | None = None) -> None:
    """One product page: totals, order costs, months, marketplaces, sizes and colours, stock and score."""
    global compared
    filters = Filters(organization_id, start, end, marketplace, style_code)
    sql = product_detail(connection, filters, DEFAULT_WEIGHTS)
    df = data["items"]
    df = df[df["style_code"] == style_code]
    if marketplace:
        df = df[df["marketplace_id"] == marketplace]
    now = df[(df["order_day"] >= start) & (df["order_day"] <= end)]
    if sql is None or now.empty:
        raise SystemExit(f"{name}: no such product or no sales for it. Check the CSV files.")

    def with_costs(rows: pd.DataFrame) -> dict:
        numbers = summarise(rows, None)
        numbers["order_costs"] = rows["item_expense"].sum()
        numbers["after_order_costs"] = numbers["gross_profit"] - numbers["order_costs"]
        return numbers

    def costs_differ(expected: dict, actual: dict | None) -> list[str]:
        global compared
        wrong = differences(expected, actual)
        if actual is not None:
            for key in ("order_costs", "after_order_costs"):
                compared += 1
                if abs(expected[key] - actual[key]) > 0.011:
                    wrong.append(f"{key}: Pandas {expected[key]:.2f}, SQL {actual[key]}")
        return wrong

    problems = [f"total {p}" for p in costs_differ(with_costs(now), sql["totals"])]

    sql_months = {row["month"]: row for row in sql["by_month"]}
    for month in months_between(start, end):
        label = month.strftime("%Y-%m")
        rows = now[pd.to_datetime(now["order_day"]).dt.strftime("%Y-%m") == label]
        problems += [f"{label} {p}" for p in differences(summarise(rows, None), sql_months.get(label))]

    sql_markets = {row["marketplace_id"]: row for row in sql["by_marketplace"]}
    for key, rows in now.groupby("marketplace_id"):
        problems += [f"{key} {p}" for p in costs_differ(with_costs(rows), sql_markets.get(key))]

    variants = read("product_variants")[["variant_id", "sku"]]
    now = now.merge(variants, on="variant_id")
    sql_variants = {row["sku"]: row for row in sql["variants"]}
    for key, rows in now.groupby("sku"):
        problems += [f"{key} {p}" for p in costs_differ(with_costs(rows), sql_variants.get(key))]

    snaps = data["snapshots"].merge(variants, on="variant_id")
    stock_day = max(d for d in snaps["day"] if d <= end)
    stock = snaps[snaps["day"] == stock_day].groupby("sku")["on_hand"].sum()
    for row in sql["variants"]:
        if row["sku"] in stock.index:
            compared += 1
            if int(stock[row["sku"]]) != row["stock_units"]:
                problems.append(f"{row['sku']} stock: Pandas {int(stock[row['sku']])}, SQL {row['stock_units']}")

    listed = next(p for p in product_report(connection, Filters(organization_id, start, end, marketplace),
                                            DEFAULT_WEIGHTS)["products"] if p["style_code"] == style_code)
    compared += 1
    if listed["score"] != sql["score"]["value"]:
        problems.append(f"score: products page {listed['score']}, product page {sql['score']['value']}")
    report(f"{name}: one product ({style_code}), with sizes, colours and stock", problems)


def check_segments(connection, organization_id, data: dict, name: str, reference: date,
                   marketplace: str | None = None) -> None:
    """RFM for every customer, worked out again in Pandas, and K-Means checked for repeatability."""
    global compared
    first = min(data["items"]["order_day"])
    sql = segment_report(connection, Filters(organization_id, reference - timedelta(days=364), reference,
                                             marketplace), first)
    df = data["items"]
    df = df[(df["order_type"] == "consumer") & (df["order_day"] <= reference)]
    if marketplace:
        df = df[df["marketplace_id"] == marketplace]
    df = df[~df["status"].isin(["cancelled", "rto"])].copy()
    orders = read("orders")[["order_id", "customer_id"]]
    refs = read("customers")[["customer_id", "external_customer_ref"]]
    df = df.merge(orders, on="order_id").merge(refs, on="customer_id")
    value = df["quantity"] * df["unit_selling_price"]
    df["net"] = value - df["refund"] - (value - df["refund"]) * df["gst_rate_percent"] / (100 + df["gst_rate_percent"])
    recent = df[df["order_day"] > reference - timedelta(days=365)]

    rfm = pd.DataFrame({
        "last": df.groupby("external_customer_ref")["order_day"].max(),
        "orders_365": recent.groupby("external_customer_ref")["order_id"].nunique(),
        "net_sales_365": recent.groupby("external_customer_ref")["net"].sum(),
    }).fillna({"orders_365": 0, "net_sales_365": 0.0})
    rfm["recency_days"] = [(reference - d).days for d in rfm["last"]]
    rfm["r"] = pd.cut(rfm["recency_days"], [-1, 30, 60, 120, 240, 10**6], labels=[5, 4, 3, 2, 1]).astype(int)
    rfm["f"] = pd.cut(rfm["orders_365"], [-1, 1, 2, 4, 7, 10**6], labels=[1, 2, 3, 4, 5]).astype(int)
    position = rfm["net_sales_365"].round(2).rank(method="max")
    rfm["m"] = [math.ceil(p * 5 / len(rfm)) for p in position]
    rfm["segment"] = [
        "Champions" if r >= 4 and f >= 4 else "Loyal" if r >= 3 and f >= 3 else "Promising" if r >= 3
        else "At risk" if f >= 3 else "Hibernating" for r, f in zip(rfm["r"], rfm["f"])]

    problems = []
    got = {c["customer"]: c for c in sql["customers"]}
    compared += 1
    if set(got) != set(rfm.index):
        problems.append(f"customers: Pandas {len(rfm)}, SQL {len(got)}")
    for ref, row in rfm.iterrows():
        mine = got.get(ref)
        if mine is None:
            continue
        for key in ("recency_days", "orders_365", "r", "f", "m", "segment"):
            compared += 1
            if mine[key] != (row[key] if key == "segment" else int(row[key])):
                problems.append(f"{ref} {key}: Pandas {row[key]}, SQL {mine[key]}")
        compared += 1
        if abs(mine["net_sales_365"] - row["net_sales_365"]) > 0.011:
            problems.append(f"{ref} net sales: Pandas {row['net_sales_365']:.2f}, SQL {mine['net_sales_365']}")
    counts = rfm["segment"].value_counts()
    for seg in sql["segments"]:
        compared += 1
        if seg["customers"] != int(counts.get(seg["name"], 0)):
            problems.append(f"{seg['name']}: Pandas {int(counts.get(seg['name'], 0))}, SQL {seg['customers']}")
    report(f"{name}: RFM scores and segment of all {len(rfm)} customers", problems)

    problems = []
    km = sql["kmeans"]
    if km is None:
        problems.append("K-Means did not run")
    else:
        again = segment_report(connection, Filters(organization_id, reference - timedelta(days=364), reference,
                                                   marketplace), first)["kmeans"]
        compared += 3
        if [c["customers"] for c in again["clusters"]] != [c["customers"] for c in km["clusters"]]:
            problems.append("a second run gave different clusters")
        if sum(c["customers"] for c in km["clusters"]) != len(rfm):
            problems.append("cluster sizes do not add up to the customers")
        stable = [t for t in km["tried"] if t["stability"] >= STABLE_ENOUGH] or km["tried"]
        if km["chosen_clusters"] != max(stable, key=lambda t: (t["silhouette"], -t["k"]))["k"]:
            problems.append("the chosen cluster count is not the best stable one")
    report(f"{name}: K-Means repeats exactly and picks the best stable cluster count", problems)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("business", help="Name of the business that holds the demo data")
    business = parser.parse_args().business

    data = load()
    days = data["items"]["order_day"]
    first, last = min(days), max(days)
    with get_admin_engine().connect() as connection:
        transaction = connection.begin()
        try:
            check_worked_example(connection)
            connection.execute(text("reset role"))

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
            if demo_orders != data["items"]["order_id"].nunique():
                raise SystemExit(
                    f"This business has {demo_orders} demo orders, the CSV files have "
                    f"{data['items']['order_id'].nunique()}. Load the demo data again with --replace."
                )

            # Run the report exactly as the backend does.
            connection.execute(text(f"set local role {APP_ROLE}"))
            connection.execute(text("select set_config('app.user_id', :id, true)"), {"id": str(owner)})

            check_case(connection, organization_id, data, "Whole demo period", first, last, last)
            check_case(connection, organization_id, data, "Last 90 days", last - timedelta(days=89), last, last)
            month_end = date(last.year, last.month, 1) - timedelta(days=1)
            check_case(connection, organization_id, data, "One month, Myntra only",
                       date(month_end.year, month_end.month, 1), month_end, last, "myntra")
            check_case(connection, organization_id, data, "Last 12 months, Blinkit purchase orders",
                       last - timedelta(days=364), last, last, "blinkit")
            check_products(connection, organization_id, data, "Products, last 90 days", last - timedelta(days=89), last)
            check_products(connection, organization_id, data, "Products, last 12 months", last - timedelta(days=364), last)
            best = data["items"].groupby("style_code")["quantity"].sum().idxmax()
            check_product_detail(connection, organization_id, data, "Product page, last 90 days",
                                 last - timedelta(days=89), last, best)
            check_product_detail(connection, organization_id, data, "Product page, last 12 months, Myntra only",
                                 last - timedelta(days=364), last, best, "myntra")
            check_segments(connection, organization_id, data, "Customers on the last day", last)
            check_segments(connection, organization_id, data, "Customers 90 days earlier, Myntra only",
                           last - timedelta(days=90), "myntra")
        finally:
            transaction.rollback()

    print(f"\nCompared {compared:,} numbers.")
    if failures:
        raise SystemExit(f"{failures} check(s) failed. Do not trust the dashboard until this is fixed.")
    print("All checks passed. SQL and Pandas agree, and the worked example matches the plan.")


if __name__ == "__main__":
    main()
