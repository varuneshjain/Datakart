"""Save checked rows into one organization's tables.

Runs inside a user_session, so the database's security rules decide
what may be written. Rows already in the database are skipped, so the
same file can be uploaded twice without making duplicates.
"""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.importers.templates import CheckedFile, RowError

IST = timezone(timedelta(hours=5, minutes=30))


def gst_rate(rates: list, unit_price: Decimal, ordered_at: datetime) -> Decimal:
    day = ordered_at.astimezone(IST).date()
    for row in rates:
        if row.effective_from <= day and (row.effective_to is None or day < row.effective_to) and (
            row.max_unit_price is None or unit_price <= row.max_unit_price
        ):
            return row.rate_percent
    raise ValueError(f"No GST rate for {day}")


def save_products(session: Session, organization_id: UUID, batch_id: UUID, checked: CheckedFile) -> int:
    saved = 0
    categories = {
        name.lower(): category_id
        for category_id, name in session.execute(
            text("select id, name from app.categories where organization_id = :org"),
            {"org": organization_id},
        )
    }
    products = {
        code.lower(): product_id
        for product_id, code in session.execute(
            text("select id, style_code from app.products where organization_id = :org"),
            {"org": organization_id},
        )
    }
    variants = {
        sku.lower(): variant_id
        for variant_id, sku in session.execute(
            text("select id, sku from app.product_variants where organization_id = :org"),
            {"org": organization_id},
        )
    }
    latest_cost = dict(session.execute(
        text(
            "select distinct on (variant_id) variant_id, unit_cost from app.variant_costs "
            "where organization_id = :org order by variant_id, effective_from desc"
        ),
        {"org": organization_id},
    ).all())

    for row in checked.rows:
        category = row["category"].lower()
        if category not in categories:
            categories[category] = session.execute(
                text("insert into app.categories (organization_id, name) values (:org, :name) returning id"),
                {"org": organization_id, "name": row["category"]},
            ).scalar_one()
        style = row["style_code"].lower()
        if style not in products:
            products[style] = session.execute(
                text(
                    "insert into app.products (organization_id, category_id, style_code, name, gender, data_source) "
                    "values (:org, :category, :code, :name, :gender, 'csv_import') returning id"
                ),
                {"org": organization_id, "category": categories[category], "code": row["style_code"],
                 "name": row["product_name"], "gender": row.get("gender")},
            ).scalar_one()
        sku = row["sku"].lower()
        if sku not in variants:
            variants[sku] = session.execute(
                text(
                    "insert into app.product_variants "
                    "(organization_id, product_id, sku, size, colour, mrp, data_source) "
                    "values (:org, :product, :sku, :size, :colour, :mrp, 'csv_import') returning id"
                ),
                {"org": organization_id, "product": products[style], "sku": row["sku"],
                 "size": row["size"], "colour": row["colour"], "mrp": row["mrp"]},
            ).scalar_one()
            saved += 1
        cost = row.get("unit_cost")
        if cost is not None and latest_cost.get(variants[sku]) != cost:
            session.execute(
                text(
                    "insert into app.variant_costs (organization_id, variant_id, unit_cost, effective_from) "
                    "values (:org, :variant, :cost, :today) "
                    "on conflict (organization_id, variant_id, effective_from) "
                    "do update set unit_cost = excluded.unit_cost"
                ),
                {"org": organization_id, "variant": variants[sku], "cost": cost,
                 "today": datetime.now(IST).date()},
            )
            latest_cost[variants[sku]] = cost
    return saved


def save_orders(session: Session, organization_id: UUID, batch_id: UUID, checked: CheckedFile) -> int:
    variants = {
        sku.lower(): (variant_id, mrp)
        for variant_id, sku, mrp in session.execute(
            text("select id, sku, mrp from app.product_variants where organization_id = :org"),
            {"org": organization_id},
        )
    }
    rates = session.execute(
        text("select max_unit_price, rate_percent, effective_from, effective_to from app.tax_rates "
             "where product_group = 'apparel' order by max_unit_price nulls last")
    ).all()

    # Check each row against the catalogue first.
    usable = []
    for row in checked.rows:
        found = variants.get(row["sku"].lower())
        if not found:
            checked.errors.append(RowError(row["_row"], "sku", "is not in your products. Upload it in a products file first"))
            continue
        row["_variant"], catalogue_mrp = found
        row["mrp"] = row.get("mrp", catalogue_mrp)
        if row["selling_price"] > row["mrp"]:
            checked.errors.append(RowError(row["_row"], "selling_price", "is more than the MRP"))
            continue
        usable.append(row)

    by_order = defaultdict(list)
    for row in usable:
        by_order[(row["marketplace"], row["order_id"])].append(row)
    rejected = {row["_row"] for row in checked.rows} - {row["_row"] for row in usable}
    # An order with any bad row is left out whole, so no order is saved half complete.
    bad_orders = {(r["marketplace"], r["order_id"]) for r in checked.rows if r["_row"] in rejected}
    for key in bad_orders & set(by_order):
        for r in by_order.pop(key):
            checked.errors.append(RowError(r["_row"], "order_id", "was not saved because another row of this order has a problem"))

    existing = {
        (marketplace, order_id.lower())
        for marketplace, order_id in session.execute(
            text("select marketplace_id, external_order_id from app.orders where organization_id = :org"),
            {"org": organization_id},
        )
    }
    saved = 0
    for (marketplace, order_id), rows in by_order.items():
        if (marketplace, order_id.lower()) in existing:
            continue
        first = rows[0]
        customer_id = None
        if first.get("customer_id"):
            customer_id = session.execute(
                text(
                    "insert into app.customers (organization_id, marketplace_id, external_customer_ref, city, state, "
                    "pincode, data_source, import_batch_id) values (:org, :mp, :ref, :city, :state, :pin, "
                    "'csv_import', :batch) on conflict (organization_id, marketplace_id, external_customer_ref) "
                    "do update set external_customer_ref = excluded.external_customer_ref returning id"
                ),
                {"org": organization_id, "mp": marketplace, "ref": first["customer_id"],
                 "city": first.get("customer_city"), "state": first.get("ship_state"),
                 "pin": first.get("customer_pincode"), "batch": batch_id},
            ).scalar_one()
        new_order = session.execute(
            text(
                "insert into app.orders (organization_id, marketplace_id, external_order_id, order_type, "
                "customer_id, ordered_at, ship_to_state, data_source, import_batch_id) values "
                "(:org, :mp, :oid, :type, :customer, :at, :state, 'csv_import', :batch) returning id"
            ),
            {"org": organization_id, "mp": marketplace, "oid": order_id, "type": first["order_type"],
             "customer": customer_id, "at": first["order_date"], "state": first.get("ship_state"),
             "batch": batch_id},
        ).scalar_one()
        session.execute(
            text(
                "insert into app.order_items (organization_id, order_id, variant_id, quantity, mrp, "
                "unit_selling_price, gst_rate_percent, status) values "
                "(:org, :order, :variant, :qty, :mrp, :price, :gst, :status)"
            ),
            [
                {"org": organization_id, "order": new_order, "variant": r["_variant"], "qty": r["quantity"],
                 "mrp": r["mrp"], "price": r["selling_price"],
                 "gst": gst_rate(rates, r["selling_price"], r["order_date"]), "status": r["status"]}
                for r in rows
            ],
        )
        saved += len(rows)
    return saved
