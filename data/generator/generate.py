"""Create the synthetic demo dataset as CSV files in data/synthetic.

Run from the project folder:
    backend\\.venv\\Scripts\\python.exe data\\generator\\generate.py

The same command always creates exactly the same files.

A bigger dataset for load testing goes to its own folder, so the demo files stay as they are:
    backend\\.venv\\Scripts\\python.exe data\\generator\\generate.py --orders 50000 --customers 10000 --out data\\load
"""

import argparse
import csv
import math
import random
import sys
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import config as c  # noqa: E402
from validate import validate  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "synthetic"
IST = timezone(timedelta(hours=5, minutes=30))
DAYS = [c.START + timedelta(days=i) for i in range((c.END - c.START).days + 1)]

rng = random.Random(c.SEED)
MAX_ORDERS_PER_CUSTOMER = 30
DEMO_ORDERS = c.ORDERS  # the order count the stock levels below were tuned for


def money(value: float | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def moment(day: date, start_hour: int = 8, end_hour: int = 23) -> datetime:
    """A random time on this day in India, stored in UTC."""
    minutes = rng.randrange(start_hour * 60, end_hour * 60)
    local = datetime.combine(day, time(minutes // 60, minutes % 60), IST)
    return local.astimezone(timezone.utc)


def gst_rate(unit_price: Decimal, on: date) -> Decimal:
    limit = 2500 if on >= date(2025, 9, 22) else 1000
    if unit_price <= limit:
        return Decimal("5.00")
    return Decimal("18.00") if on >= date(2025, 9, 22) else Decimal("12.00")


def sale_on(day: date) -> tuple[float, float]:
    """Extra discount and extra demand on this day."""
    for start, end, discount, demand in c.SALES:
        if start <= day <= end:
            return discount, demand
    return 1.0, 1.0


def build_catalogue():
    categories, products, variants, costs = [], [], [], []
    per_category = c.PRODUCTS // len(c.CATEGORIES)
    for ci, (name, code, gender, sizes, (low, high), cost_share, returns, months) in enumerate(c.CATEGORIES):
        category_id = f"CAT{ci + 1:02d}"
        categories.append(dict(category_id=category_id, name=name))
        for n in range(per_category):
            product_id = f"P{len(products) + 1:03d}"
            noun = name[:-1] if name.endswith("s") and name not in ("Jeans", "Track Pants", "Kids Sets", "Ethnic Sets", "Dresses") else name
            if name == "Dresses":
                noun = "Dress"
            colour = rng.choice(c.COLOURS)
            fabric = rng.choice(c.FABRICS)
            products.append(dict(
                product_id=product_id, category_id=category_id,
                style_code=f"MM-{code}-{n + 1:03d}",
                name=f"{rng.choice(c.FITS)} {fabric} {noun}",
                gender=gender,
                # Hidden from the output: how popular the product is.
                _popularity=0.0, _category=ci,
            ))
            mrp = money(round(rng.uniform(low, high) / 100) * 100 - 1)
            start = rng.randrange(len(sizes) - c.VARIANTS_PER_PRODUCT + 1)
            for size in sizes[start:start + c.VARIANTS_PER_PRODUCT]:
                variant_id = f"V{len(variants) + 1:04d}"
                variants.append(dict(
                    variant_id=variant_id, product_id=product_id,
                    sku=f"MM-{code}-{n + 1:03d}-{colour[:3].upper()}-{size}",
                    size=size, colour=colour, mrp=mrp,
                ))
                unit_cost = money(float(mrp) * cost_share * rng.uniform(0.9, 1.1))
                costs.append(dict(variant_id=variant_id, unit_cost=unit_cost,
                                  effective_from=c.START))
                if rng.random() < 0.2:
                    costs.append(dict(variant_id=variant_id,
                                      unit_cost=money(float(unit_cost) * rng.uniform(1.05, 1.12)),
                                      effective_from=date(2026, 4, 1)))
    # A few products sell far more than the rest.
    order = list(range(len(products)))
    rng.shuffle(order)
    for rank, index in enumerate(order, start=1):
        products[index]["_popularity"] = rank ** -0.8
    return categories, products, variants, costs


def build_customers():
    customers = []
    names = list(c.MARKETPLACES)
    shares = [c.MARKETPLACES[m]["share"] for m in names]
    for n in range(c.CUSTOMERS):
        marketplace = rng.choices(names, shares)[0]
        city, state, prefix = rng.choice(c.CITIES)
        customers.append(dict(
            customer_id=f"C{n + 1:04d}", marketplace_id=marketplace,
            external_customer_ref=f"DEMO-{marketplace[:3].upper()}-{n + 1:05d}",
            city=city, state=state, pincode=f"{prefix}{rng.randrange(1, 1000):03d}",
        ))
    return customers


def order_count_per_customer(total: int) -> list[int]:
    """Every customer orders at least once. Many order once, a few often."""
    weights = [rng.paretovariate(1.3) - 1 for _ in range(c.CUSTOMERS)]
    scale = (total - c.CUSTOMERS) / sum(weights)
    counts = [min(MAX_ORDERS_PER_CUSTOMER, 1 + int(w * scale)) for w in weights]
    while sum(counts) < total:
        i = rng.randrange(c.CUSTOMERS)
        if 1 < counts[i] < MAX_ORDERS_PER_CUSTOMER:
            counts[i] += 1
    while sum(counts) > total:
        i = rng.randrange(c.CUSTOMERS)
        if counts[i] > 1:
            counts[i] -= 1
    return counts


def build_order_dates(customers, consumer_orders: int):
    """Each customer is active for a while, then some stop buying."""
    weights = []
    for day in DAYS:
        _, demand = sale_on(day)
        weights.append(demand)
    headers = []
    for customer, count in zip(customers, order_count_per_customer(consumer_orders)):
        first = rng.randrange(len(DAYS) - 30)
        # Loyal customers stay longer. Others stop after a few months.
        stays = len(DAYS) if rng.random() < 0.45 else rng.randrange(60, 360)
        last = min(len(DAYS) - 1, first + max(stays, count * 7))
        window = list(range(first, last + 1))
        chosen = rng.choices(window, [weights[i] for i in window], k=count - 1)
        for index in sorted([first, *chosen]):
            headers.append(dict(customer=customer, day=DAYS[index]))
    return headers


def pick_variant(products_by_category, variants_by_product, stock, day: date):
    month = day.month - 1
    for _ in range(20):
        ci = rng.choices(range(len(c.CATEGORIES)),
                         [c.CATEGORIES[i][7][month] for i in range(len(c.CATEGORIES))])[0]
        products = products_by_category[ci]
        product = rng.choices(products, [p["_popularity"] for p in products])[0]
        variant = rng.choice(variants_by_product[product["product_id"]])
        if stock[variant["variant_id"]] > 0:
            return product, variant
    return None, None


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the synthetic demo dataset.")
    parser.add_argument("--orders", type=int, default=c.ORDERS, help=f"orders in total (default {c.ORDERS})")
    parser.add_argument("--customers", type=int, default=c.CUSTOMERS, help=f"customers (default {c.CUSTOMERS})")
    parser.add_argument("--out", type=Path, default=OUT, help="folder for the CSV files (default data/synthetic)")
    args = parser.parse_args()
    if args.customers < 10 or args.orders < 2 * args.customers:
        raise SystemExit("Use at least 10 customers and at least twice as many orders as customers.")
    c.ORDERS, c.CUSTOMERS = args.orders, args.customers
    out = args.out.resolve()

    categories, products, variants, costs = build_catalogue()
    customers = build_customers()
    variant_by_id = {v["variant_id"]: v for v in variants}
    product_by_id = {p["product_id"]: p for p in products}
    products_by_category = defaultdict(list)
    for p in products:
        products_by_category[p["_category"]].append(p)
    variants_by_product = defaultdict(list)
    for v in variants:
        variants_by_product[v["product_id"]].append(v)

    # Purchase orders from Blinkit and Zepto on a fixed rhythm.
    po_headers = []
    for platform, rule in c.PURCHASE_ORDER_PLATFORMS.items():
        day = c.START + timedelta(days=rng.randrange(rule["every_days"]))
        while day <= c.END:
            po_headers.append(dict(platform=platform, day=day))
            day += timedelta(days=rule["every_days"] + rng.randrange(-2, 3))
    headers = build_order_dates(customers, c.ORDERS - len(po_headers))
    headers += po_headers
    headers.sort(key=lambda h: (h["day"], h.get("platform", ""), h.get("customer", {}).get("customer_id", "")))

    # Stock moves day by day. Some products are kept low on purpose.
    # Stock levels were set for the demo's order count; a bigger dataset keeps more stock.
    stock_scale = c.ORDERS / DEMO_ORDERS
    stock = {}
    reorder = {}
    for v in variants:
        popularity = product_by_id[v["product_id"]]["_popularity"]
        target = max(4, int(popularity * 120 * stock_scale))
        if rng.random() < 0.15:
            target = max(2, target // 3)
        reorder[v["variant_id"]] = target
        stock[v["variant_id"]] = target * 2
    arriving = defaultdict(list)  # day -> [(variant_id, units)]
    pending = set()
    resellable_back = defaultdict(list)

    orders, items, returns, expenses, snapshots = [], [], [], [], []
    by_day = defaultdict(list)
    for h in headers:
        by_day[h["day"]].append(h)

    for day in DAYS:
        for variant_id, units in arriving.pop(day, []):
            stock[variant_id] += units
            pending.discard(variant_id)
        for variant_id, units in resellable_back.pop(day, []):
            stock[variant_id] += units

        for h in by_day.get(day, []):
            order_id = f"O{len(orders) + 1:05d}"
            ordered_at = moment(day)
            if "platform" in h:
                orders.append(dict(
                    order_id=order_id, marketplace_id=h["platform"],
                    external_order_id=f"DEMO-PO-{h['platform'][:3].upper()}-{len(orders) + 1:05d}",
                    order_type="platform_po", customer_id="", ordered_at=ordered_at,
                    ship_to_state=rng.choice(["Delhi", "Maharashtra", "Karnataka"]),
                ))
                lines = rng.randint(3, 6)
                rule = c.PURCHASE_ORDER_PLATFORMS[h["platform"]]
                cancelled = rng.random() < 0.03
                for _ in range(lines):
                    product, variant = pick_variant(products_by_category, variants_by_product, stock, day)
                    if not variant:
                        continue
                    units = min(stock[variant["variant_id"]], rng.randint(2, 8))
                    if not cancelled:
                        stock[variant["variant_id"]] -= units
                    price = money(float(variant["mrp"]) * rule["price_share_of_mrp"])
                    shipped = None if cancelled else moment(day + timedelta(days=1), 9, 18)
                    items.append(dict(
                        item_id=f"I{len(items) + 1:06d}", order_id=order_id,
                        variant_id=variant["variant_id"], quantity=units, mrp=variant["mrp"],
                        unit_selling_price=price, gst_rate_percent=gst_rate(price, day),
                        status="cancelled" if cancelled else "delivered",
                        shipped_at=shipped or "",
                        delivered_at="" if cancelled else shipped + timedelta(days=rng.randint(1, 3)),
                        _day=day, _marketplace=h["platform"],
                    ))
                continue

            customer = h["customer"]
            marketplace = customer["marketplace_id"]
            rule = c.MARKETPLACES[marketplace]
            orders.append(dict(
                order_id=order_id, marketplace_id=marketplace,
                external_order_id=f"DEMO-{marketplace[:3].upper()}-{len(orders) + 1:06d}",
                order_type="consumer", customer_id=customer["customer_id"],
                ordered_at=ordered_at, ship_to_state=customer["state"],
            ))
            lines = rng.choices([1, 2, 3], [0.72, 0.21, 0.07])[0]
            whole_order_cancelled = rng.random() < c.CANCEL_RATE
            rto = not whole_order_cancelled and rng.random() < rule["rto"]
            extra_discount, _ = sale_on(day)
            for _ in range(lines):
                product, variant = pick_variant(products_by_category, variants_by_product, stock, day)
                if not variant:
                    continue
                units = 1 if rng.random() < 0.9 else 2
                units = min(units, stock[variant["variant_id"]])
                discount = min(0.7, rule["discount"] * extra_discount * rng.uniform(0.7, 1.3))
                price = money(round(float(variant["mrp"]) * (1 - discount)))
                item = dict(
                    item_id=f"I{len(items) + 1:06d}", order_id=order_id,
                    variant_id=variant["variant_id"], quantity=units, mrp=variant["mrp"],
                    unit_selling_price=price, gst_rate_percent=gst_rate(price, day),
                    status="placed", shipped_at="", delivered_at="",
                    _day=day, _marketplace=marketplace,
                )
                items.append(item)
                if whole_order_cancelled:
                    item["status"] = "cancelled"
                    continue
                stock[variant["variant_id"]] -= units
                age = (c.END - day).days
                if age < 2:
                    continue
                item["shipped_at"] = moment(day + timedelta(days=1), 9, 19)
                item["status"] = "shipped"
                travel = rng.randint(2, 7)
                if age < 1 + travel:
                    continue
                if rto:
                    item["status"] = "rto"
                    resellable_back[day + timedelta(days=1 + travel * 2)].append((variant["variant_id"], units))
                    continue
                item["delivered_at"] = item["shipped_at"] + timedelta(days=travel)
                item["status"] = "delivered"
                return_rate = c.CATEGORIES[product["_category"]][6] * rule["returns"]
                back_day = day + timedelta(days=1 + travel + rng.randint(2, 9))
                if back_day <= c.END and rng.random() < return_rate:
                    item["status"] = "returned"
                    condition = "resellable" if rng.random() < 0.8 else "damaged"
                    returns.append(dict(
                        return_id=f"R{len(returns) + 1:05d}", item_id=item["item_id"],
                        quantity=units, returned_at=moment(back_day, 9, 19),
                        reason=rng.choice(["Size too small", "Size too large", "Colour different from photo",
                                           "Quality not as expected", "Changed my mind"]),
                        condition=condition, refund_amount=money(price * units),
                    ))
                    if condition == "resellable":
                        resellable_back[back_day + timedelta(days=1)].append((variant["variant_id"], units))

        # Reorder when stock runs low. New stock takes 7 to 20 days.
        for v in variants:
            vid = v["variant_id"]
            if stock[vid] <= reorder[vid] // 2 and vid not in pending:
                arrive = day + timedelta(days=rng.randint(7, 20))
                arriving[arrive].append((vid, reorder[vid] * 2))
                pending.add(vid)
        for v in variants:
            snapshots.append(dict(variant_id=v["variant_id"], location=c.LOCATION,
                                  snapshot_date=day, on_hand=stock[v["variant_id"]]))

    # Costs for each item, and advertising for each month.
    for item in items:
        if item["status"] in ("cancelled", "placed"):
            continue
        marketplace = item["_marketplace"]
        if marketplace in c.PURCHASE_ORDER_PLATFORMS:
            continue
        rule = c.MARKETPLACES[marketplace]
        value = item["unit_selling_price"] * item["quantity"]
        when = item["_day"]
        if rule["commission"] and item["status"] != "rto":
            expenses.append(dict(expense_type="commission", amount=money(float(value) * rule["commission"]),
                                 incurred_on=when, marketplace_id=marketplace, order_item_id=item["item_id"]))
        expenses.append(dict(expense_type="shipping", amount=money(rule["shipping"] * item["quantity"]),
                             incurred_on=when, marketplace_id=marketplace, order_item_id=item["item_id"]))
        if rule["fixed_fee"]:
            expenses.append(dict(expense_type="platform_fee", amount=money(rule["fixed_fee"] * item["quantity"]),
                                 incurred_on=when, marketplace_id=marketplace, order_item_id=item["item_id"]))
        if item["status"] in ("returned", "rto"):
            expenses.append(dict(expense_type="return_shipping", amount=money(c.RETURN_SHIPPING * item["quantity"]),
                                 incurred_on=when, marketplace_id=marketplace, order_item_id=item["item_id"]))
    cost_of = defaultdict(list)
    for row in costs:
        cost_of[row["variant_id"]].append(row)
    item_by_id = {i["item_id"]: i for i in items}
    for r in returns:
        if r["condition"] == "damaged":
            item = item_by_id[r["item_id"]]
            unit_cost = max((k for k in cost_of[item["variant_id"]] if k["effective_from"] <= item["_day"]),
                            key=lambda k: k["effective_from"])["unit_cost"]
            expenses.append(dict(expense_type="return_writeoff", amount=money(unit_cost * r["quantity"]),
                                 incurred_on=r["returned_at"].astimezone(IST).date(),
                                 marketplace_id=item["_marketplace"], order_item_id=item["item_id"]))
    month = date(c.START.year, c.START.month, 1)
    while month <= c.END:
        for marketplace, amount in c.ADVERTISING_PER_MONTH.items():
            expenses.append(dict(expense_type="advertising", amount=money(amount * rng.uniform(0.8, 1.2)),
                                 incurred_on=month, marketplace_id=marketplace, order_item_id=""))
        month = date(month.year + month.month // 12, month.month % 12 + 1, 1)
    for n, e in enumerate(expenses, start=1):
        e["expense_id"] = f"E{n:06d}"

    # Monthly payouts from each marketplace.
    settlements = []
    month = date(c.START.year, c.START.month, 1)
    while month <= c.END:
        next_month = date(month.year + month.month // 12, month.month % 12 + 1, 1)
        if next_month + timedelta(days=10) > c.END:
            break
        for marketplace in [*c.MARKETPLACES, *c.PURCHASE_ORDER_PLATFORMS]:
            sold = [i for i in items if i["_marketplace"] == marketplace and i["status"] in ("delivered", "returned")
                    and month <= i["_day"] < next_month]
            refunds = sum((r["refund_amount"] for r in returns if item_by_id[r["item_id"]] in sold), Decimal(0))
            gross = sum((i["unit_selling_price"] * i["quantity"] for i in sold), Decimal(0)) - refunds
            fees = sum((e["amount"] for e in expenses if e["marketplace_id"] == marketplace
                        and e["expense_type"] in ("commission", "shipping", "platform_fee", "return_shipping")
                        and month <= e["incurred_on"] < next_month), Decimal(0))
            withheld = money(gross * Decimal(c.TCS_PERCENT) / 100) if marketplace in c.MARKETPLACES else Decimal("0.00")
            settlements.append(dict(
                settlement_id=f"S{len(settlements) + 1:04d}", marketplace_id=marketplace,
                external_ref=f"DEMO-SET-{marketplace[:3].upper()}-{month:%Y%m}",
                period_start=month, period_end=next_month - timedelta(days=1),
                gross_amount=money(gross), fees=money(fees), tax_withheld=withheld,
                net_paid=money(gross - fees - withheld), paid_on=next_month + timedelta(days=7),
            ))
        month = next_month

    inventory = [dict(variant_id=v["variant_id"], location=c.LOCATION, on_hand=stock[v["variant_id"]])
                 for v in variants]
    connections = [dict(marketplace_id=m, business_model="marketplace") for m in c.MARKETPLACES]
    connections += [dict(marketplace_id=m, business_model="purchase_order") for m in c.PURCHASE_ORDER_PLATFORMS]

    tables = {
        "marketplace_connections": connections,
        "categories": categories,
        "products": products,
        "product_variants": variants,
        "variant_costs": costs,
        "customers": customers,
        "orders": orders,
        "order_items": items,
        "returns": returns,
        "expenses": expenses,
        "settlements": settlements,
        "inventory": inventory,
        "inventory_snapshots": snapshots,
    }
    problems = validate(tables)
    if problems:
        for p in problems[:30]:
            print("PROBLEM:", p)
        raise SystemExit(f"{len(problems)} problem(s). The files were not written.")

    out.mkdir(parents=True, exist_ok=True)
    if out != OUT:
        # Bigger datasets are for testing only and can be made again, so git leaves them out.
        (out / ".gitignore").write_text("*\n", encoding="utf-8")
    for name, rows in tables.items():
        write(out / f"{name}.csv", rows)
        print(f"{name:<24} {len(rows):>8,} rows")
    print(f"All files are in {out}")


def write(path: Path, rows: list[dict]) -> None:
    columns = [k for k in rows[0] if not k.startswith("_")]
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow([*columns, "data_label"])
        for row in rows:
            values = []
            for k in columns:
                v = row[k]
                values.append(v.isoformat() if isinstance(v, (date, datetime)) else v)
            writer.writerow([*values, c.LABEL])


if __name__ == "__main__":
    main()
