"""Load the synthetic demo data into one organization.

    .venv\\Scripts\\python.exe -m scripts.load_demo_data "Business name"

Add --replace to remove that organization's earlier demo data first.
Add --data data\\load to load the bigger load-test dataset instead of data\\synthetic.
The data is added as the organization's owner, so the database's security
rules make sure nothing reaches any other organization.
"""

import argparse
import csv
import uuid
from datetime import datetime, timezone
from pathlib import Path

from psycopg import sql

from scripts.admin_database import APP_ROLE, get_admin_engine

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "synthetic"
LABEL = "SYNTHETIC DEMO DATA"
CHUNK = 5000

# Each table: CSV file, its ID column (if any), and the database columns
# with their types. Values come from the CSV unless the loader fills them in.
TABLES = [
    ("categories", "category_id", [("name", "text")]),
    ("products", "product_id", [
        ("category_id", "uuid"), ("style_code", "text"), ("name", "text"), ("gender", "text"),
    ]),
    ("product_variants", "variant_id", [
        ("product_id", "uuid"), ("sku", "text"), ("size", "text"), ("colour", "text"),
        ("mrp", "numeric"),
    ]),
    ("variant_costs", None, [
        ("variant_id", "uuid"), ("unit_cost", "numeric"), ("effective_from", "date"),
    ]),
    ("customers", "customer_id", [
        ("marketplace_id", "text"), ("external_customer_ref", "text"), ("city", "text"),
        ("state", "text"), ("pincode", "text"),
    ]),
    ("orders", "order_id", [
        ("marketplace_id", "text"), ("external_order_id", "text"), ("order_type", "text"),
        ("customer_id", "uuid"), ("ordered_at", "timestamptz"), ("ship_to_state", "text"),
    ]),
    ("order_items", "item_id", [
        ("order_id", "uuid"), ("variant_id", "uuid"), ("quantity", "integer"),
        ("mrp", "numeric"), ("unit_selling_price", "numeric"),
        ("gst_rate_percent", "numeric"), ("status", "text"),
        ("shipped_at", "timestamptz"), ("delivered_at", "timestamptz"),
    ]),
    ("returns", None, [
        ("item_id", "uuid"), ("quantity", "integer"), ("returned_at", "timestamptz"),
        ("reason", "text"), ("condition", "text"), ("refund_amount", "numeric"),
    ]),
    ("expenses", None, [
        ("expense_type", "text"), ("amount", "numeric"), ("incurred_on", "date"),
        ("marketplace_id", "text"), ("order_item_id", "uuid"),
    ]),
    ("settlements", None, [
        ("marketplace_id", "text"), ("external_ref", "text"), ("period_start", "date"),
        ("period_end", "date"), ("gross_amount", "numeric"), ("fees", "numeric"),
        ("tax_withheld", "numeric"), ("net_paid", "numeric"), ("paid_on", "date"),
    ]),
    ("inventory", None, [
        ("variant_id", "uuid"), ("location", "text"), ("on_hand", "integer"),
    ]),
    ("inventory_snapshots", None, [
        ("variant_id", "uuid"), ("location", "text"), ("snapshot_date", "date"),
        ("on_hand", "integer"),
    ]),
]

# CSV column -> the table whose new IDs it points to.
LINKS = {
    "category_id": "categories", "product_id": "products", "variant_id": "product_variants",
    "customer_id": "customers", "order_id": "orders", "item_id": "order_items",
    "order_item_id": "order_items",
}
# CSV column name -> database column name, where they differ.
RENAME = {("returns", "item_id"): "order_item_id"}
WITH_SOURCE = {"products", "product_variants", "customers", "orders", "returns",
               "expenses", "settlements"}
WITH_BATCH = {"customers", "orders", "returns", "expenses", "settlements"}


def read(name: str, folder: Path = DATA_DIR) -> list[dict]:
    path = folder / f"{name}.csv"
    if not path.exists():
        raise SystemExit(f"{path} not found. Run data\\generator\\generate.py first.")
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    if any(row.get("data_label") != LABEL for row in rows):
        raise SystemExit(f"{path.name} has rows that are not labelled {LABEL}.")
    return rows


def insert(cursor, table: str, columns: list[tuple[str, str]], rows: list[list]) -> None:
    """Add many rows quickly, a few thousand per database call."""
    names = sql.SQL(", ").join(sql.Identifier(name) for name, _ in columns)
    arrays = sql.SQL(", ").join(
        sql.SQL("%s::{}[]").format(sql.SQL(kind)) for _, kind in columns
    )
    statement = sql.SQL("insert into app.{} ({}) select * from unnest({})").format(
        sql.Identifier(table), names, arrays
    )
    for start in range(0, len(rows), CHUNK):
        chunk = rows[start:start + CHUNK]
        cursor.execute(statement, [list(column) for column in zip(*chunk)])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("organization", help="the business name, as shown on the dashboard")
    parser.add_argument("--replace", action="store_true", help="remove earlier demo data first")
    parser.add_argument("--data", type=Path, default=DATA_DIR,
                        help="folder with the CSV files (default data/synthetic)")
    args = parser.parse_args()
    folder = args.data.resolve()

    tables = {name: read(name, folder) for name, _, _ in TABLES}
    connections = read("marketplace_connections", folder)

    connection = get_admin_engine().raw_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select o.id, m.user_id
                from app.organizations as o
                join app.organization_members as m
                  on m.organization_id = o.id and m.role = 'owner'
                where lower(o.name) = lower(btrim(%s))
                order by m.created_at
                """,
                (args.organization,),
            )
            found = cursor.fetchall()
            organization_ids = {row[0] for row in found}
            if len(organization_ids) != 1:
                raise SystemExit(
                    f'No single business is named "{args.organization}". '
                    "Use the name shown on your dashboard."
                    if not found
                    else "More than one business has that name."
                )
            organization_id, owner_id = found[0]

            # From here on, act as the owner so the security rules apply.
            cursor.execute(sql.SQL("set local role {}").format(sql.Identifier(APP_ROLE)))
            cursor.execute("select set_config('app.user_id', %s, true)", (str(owner_id),))

            # Every query names this business: the owner may belong to other businesses too, and
            # the security rules would let these queries see and change those as well.
            org = {"org": organization_id}
            cursor.execute(
                "select data_source, count(*) from app.products where organization_id = %(org)s "
                "group by data_source",
                org,
            )
            existing = dict(cursor.fetchall())
            cursor.execute(
                "select count(*) from app.orders where organization_id = %(org)s and data_source <> 'synthetic'",
                org,
            )
            real_orders = cursor.fetchone()[0]
            if real_orders or set(existing) - {"synthetic"}:
                raise SystemExit(
                    "This business already has real data. Create a separate business "
                    "for the demo, so demo and real numbers never mix."
                )
            if existing and not args.replace:
                raise SystemExit("This business already has demo data. Add --replace to load it again.")

            if existing:
                print("Removing the earlier demo data...")
                for statement in [
                    "delete from app.expenses where organization_id = %(org)s and data_source = 'synthetic'",
                    "delete from app.settlements where organization_id = %(org)s and data_source = 'synthetic'",
                    "delete from app.orders where organization_id = %(org)s and data_source = 'synthetic'",
                    "delete from app.customers where organization_id = %(org)s and data_source = 'synthetic'",
                    "delete from app.products where organization_id = %(org)s and data_source = 'synthetic'",
                    "delete from app.categories as c where c.organization_id = %(org)s and not exists "
                    "(select 1 from app.products as p where p.category_id = c.id)",
                    "delete from app.import_batches where organization_id = %(org)s and source = 'synthetic'",
                ]:
                    cursor.execute(statement, org)

            cursor.execute(
                "insert into app.import_batches (organization_id, source, file_name, created_by) "
                "values (%s, 'synthetic', %s, %s) returning id",
                (organization_id, f"data/{folder.name}", owner_id),
            )
            batch_id = cursor.fetchone()[0]

            cursor.execute(
                "insert into app.marketplace_connections (organization_id, marketplace_id, business_model) "
                "select %s, * from unnest(%s::text[], %s::text[]) "
                "on conflict (organization_id, marketplace_id) do nothing",
                (
                    organization_id,
                    [r["marketplace_id"] for r in connections],
                    [r["business_model"] for r in connections],
                ),
            )

            new_ids: dict[str, dict[str, uuid.UUID]] = {}
            total = 0
            for name, id_column, columns in TABLES:
                rows = tables[name]
                if id_column:
                    new_ids[name] = {row[id_column]: uuid.uuid4() for row in rows}
                db_columns = [("organization_id", "uuid")]
                if id_column:
                    db_columns.insert(0, ("id", "uuid"))
                db_columns += [(RENAME.get((name, col), col), kind) for col, kind in columns]
                if name in WITH_SOURCE:
                    db_columns.append(("data_source", "text"))
                if name in WITH_BATCH:
                    db_columns.append(("import_batch_id", "uuid"))

                values = []
                for row in rows:
                    line = [new_ids[name][row[id_column]]] if id_column else []
                    line.append(organization_id)
                    for col, _ in columns:
                        value = row[col] or None
                        if value is not None and col in LINKS:
                            value = new_ids[LINKS[col]][value]
                        line.append(value)
                    if name in WITH_SOURCE:
                        line.append("synthetic")
                    if name in WITH_BATCH:
                        line.append(batch_id)
                    values.append(line)

                insert(cursor, name, db_columns, values)
                total += len(values)
                print(f"{name:<24} {len(values):>8,} rows")

            cursor.execute(
                "update app.import_batches set status = 'completed', rows_read = %s, "
                "rows_saved = %s, completed_at = %s where id = %s",
                (total, total, datetime.now(timezone.utc), batch_id),
            )
        connection.commit()
        print(f"Done. {total:,} rows of {LABEL} are in this business.")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
