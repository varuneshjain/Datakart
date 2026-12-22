"""Checks that the demo dataset is complete and consistent."""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import config as c

IST = timezone(timedelta(hours=5, minutes=30))


def validate(t: dict[str, list[dict]]) -> list[str]:
    problems: list[str] = []

    def check(ok: bool, message: str) -> None:
        if not ok:
            problems.append(message)

    def unique(table: str, *keys: str) -> None:
        seen = Counter(tuple(row[k] for k in keys) for row in t[table])
        repeated = [key for key, n in seen.items() if n > 1]
        check(not repeated, f"{table}: {', '.join(keys)} repeated, such as {repeated[:3]}")

    # Sizes of the dataset
    check(len(t["products"]) == c.PRODUCTS, f"expected {c.PRODUCTS} products")
    check(len(t["product_variants"]) == c.PRODUCTS * c.VARIANTS_PER_PRODUCT, "wrong number of variants")
    check(len(t["customers"]) == c.CUSTOMERS, f"expected {c.CUSTOMERS} customers")
    check(len(t["orders"]) == c.ORDERS, f"expected {c.ORDERS} orders, got {len(t['orders'])}")

    # IDs and codes are unique
    unique("categories", "category_id")
    unique("products", "product_id")
    unique("products", "style_code")
    unique("product_variants", "variant_id")
    unique("product_variants", "sku")
    unique("product_variants", "product_id", "size", "colour")
    unique("variant_costs", "variant_id", "effective_from")
    unique("customers", "customer_id")
    unique("customers", "marketplace_id", "external_customer_ref")
    unique("orders", "order_id")
    unique("orders", "marketplace_id", "external_order_id")
    unique("order_items", "item_id")
    unique("returns", "return_id")
    unique("returns", "item_id")
    unique("expenses", "expense_id")
    unique("settlements", "marketplace_id", "external_ref")
    unique("inventory", "variant_id", "location")
    unique("inventory_snapshots", "variant_id", "location", "snapshot_date")

    categories = {r["category_id"] for r in t["categories"]}
    products = {r["product_id"] for r in t["products"]}
    variants = {r["variant_id"]: r for r in t["product_variants"]}
    customers = {r["customer_id"] for r in t["customers"]}
    orders = {r["order_id"]: r for r in t["orders"]}
    items = {r["item_id"]: r for r in t["order_items"]}

    # Every link points to a row that exists
    for r in t["products"]:
        check(r["category_id"] in categories, f"product {r['product_id']} has no category")
    for r in t["product_variants"]:
        check(r["product_id"] in products, f"variant {r['variant_id']} has no product")
    costed = {r["variant_id"] for r in t["variant_costs"] if r["effective_from"] <= c.START}
    check(set(variants) <= costed, "some variants have no cost from the first day")
    for r in t["variant_costs"]:
        check(r["variant_id"] in variants and r["unit_cost"] >= 0, f"bad cost for {r['variant_id']}")
    for r in t["product_variants"]:
        check(r["mrp"] > 0, f"variant {r['variant_id']} has no MRP")

    items_per_order = Counter(r["order_id"] for r in t["order_items"])
    orders_per_customer = Counter(r["customer_id"] for r in t["orders"] if r["customer_id"])
    check(set(orders_per_customer) == customers, "some customers have no orders")

    for o in t["orders"]:
        local_day = o["ordered_at"].astimezone(IST).date()
        check(c.START <= local_day <= c.END, f"order {o['order_id']} is outside the date range")
        check(items_per_order[o["order_id"]] > 0, f"order {o['order_id']} has no items")
        if o["order_type"] == "platform_po":
            check(not o["customer_id"], f"purchase order {o['order_id']} has a customer")
        else:
            check(o["customer_id"] in customers, f"order {o['order_id']} has no customer")

    for i in t["order_items"]:
        o = orders.get(i["order_id"])
        check(o is not None, f"item {i['item_id']} has no order")
        check(i["variant_id"] in variants, f"item {i['item_id']} has no variant")
        if o is None or i["variant_id"] not in variants:
            continue
        check(i["quantity"] > 0, f"item {i['item_id']} has no quantity")
        check(0 <= i["unit_selling_price"] <= i["mrp"], f"item {i['item_id']} costs more than MRP")
        check(i["mrp"] == variants[i["variant_id"]]["mrp"], f"item {i['item_id']} MRP does not match")
        day = o["ordered_at"].astimezone(IST).date()
        new_rules = day >= date(2025, 9, 22)
        limit = Decimal(2500 if new_rules else 1000)
        expected = Decimal(5) if i["unit_selling_price"] <= limit else Decimal(18 if new_rules else 12)
        check(i["gst_rate_percent"] == expected, f"item {i['item_id']} has the wrong GST rate")
        shipped, delivered = i["shipped_at"] or None, i["delivered_at"] or None
        if shipped:
            check(shipped >= o["ordered_at"], f"item {i['item_id']} shipped before it was ordered")
        if delivered:
            check(shipped and delivered >= shipped, f"item {i['item_id']} delivered before it shipped")
        if i["status"] in ("delivered", "returned"):
            check(delivered is not None, f"item {i['item_id']} is {i['status']} with no delivery date")
        if i["status"] == "cancelled":
            check(shipped is None, f"cancelled item {i['item_id']} was shipped")

    returned = {r["item_id"]: r for r in t["returns"]}
    for i in t["order_items"]:
        check((i["status"] == "returned") == (i["item_id"] in returned),
              f"item {i['item_id']} status does not match its return")
    for r in t["returns"]:
        i = items.get(r["item_id"])
        check(i is not None, f"return {r['return_id']} has no item")
        if i:
            check(0 < r["quantity"] <= i["quantity"], f"return {r['return_id']} has the wrong quantity")
            check(r["returned_at"] > i["delivered_at"], f"return {r['return_id']} came before delivery")
            check(r["returned_at"].astimezone(IST).date() <= c.END, f"return {r['return_id']} is in the future")

    for e in t["expenses"]:
        check(e["amount"] >= 0, f"expense {e['expense_id']} is negative")
        if e["order_item_id"]:
            check(e["order_item_id"] in items, f"expense {e['expense_id']} has no item")

    for s in t["settlements"]:
        check(s["net_paid"] == s["gross_amount"] - s["fees"] - s["tax_withheld"],
              f"settlement {s['settlement_id']} does not add up")

    # Stock is never below zero, and today's stock matches the last day
    last_day = {}
    for s in t["inventory_snapshots"]:
        check(s["on_hand"] >= 0, f"stock below zero for {s['variant_id']} on {s['snapshot_date']}")
        if s["snapshot_date"] == c.END:
            last_day[s["variant_id"]] = s["on_hand"]
    check(len(t["inventory_snapshots"]) == len(variants) * ((c.END - c.START).days + 1),
          "a day of stock is missing")
    for r in t["inventory"]:
        check(last_day.get(r["variant_id"]) == r["on_hand"], f"stock today does not match for {r['variant_id']}")

    return problems
