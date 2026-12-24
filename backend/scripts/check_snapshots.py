"""Build the churn snapshots for one business and check them for leakage.

    .venv\\Scripts\\python.exe -m scripts.check_snapshots "Business name"

1. Loads the business's customer orders exactly as the backend does (limited login, as the owner).
2. Shows which month ends are used for training and testing, with customers and churn rate.
3. Leakage: rebuilds every snapshot with all later data deleted. The features must not change.
4. For the demo business, rebuilds the test snapshot from the CSV files in data/synthetic
   and checks that both give the same features and labels.

Nothing is saved.
"""

import argparse
from datetime import timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from app.ml.snapshots import CHURN_DAYS, FEATURES, build, leaks, load_activity, snapshot, tidy
from scripts.admin_database import APP_ROLE, get_admin_engine

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "synthetic"
failures = 0


def report(name: str, problems: list[str]) -> None:
    global failures
    print(f"{'PASS' if not problems else 'FAIL'}  {name}")
    for problem in problems[:10]:
        print("      ", problem)
    failures += bool(problems)


def from_csv() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    def read(name: str) -> pd.DataFrame:
        return pd.read_csv(DATA_DIR / f"{name}.csv", dtype=str, keep_default_na=False)

    orders = read("orders")
    orders = orders[(orders["order_type"] == "consumer") & (orders["customer_id"] != "")]
    to_india = pd.Timedelta(hours=5, minutes=30)
    orders["order_day"] = (pd.to_datetime(orders["ordered_at"], utc=True) + to_india).dt.tz_localize(None).dt.normalize()
    items = read("order_items").merge(orders[["order_id", "customer_id", "marketplace_id", "order_day"]], on="order_id")
    delivered = pd.to_datetime(items["delivered_at"].replace("", None), utc=True)
    items["delivered_day"] = (delivered + to_india).dt.tz_localize(None).dt.normalize()
    items["value"] = items["quantity"].astype(int) * items["unit_selling_price"].astype(float)
    returns = read("returns").merge(items[["item_id", "customer_id", "order_day"]], on="item_id")
    returns["return_day"] = (pd.to_datetime(returns["returned_at"], utc=True) + to_india).dt.tz_localize(None).dt.normalize()
    refs = dict(zip(read("customers")["customer_id"], read("customers")["external_customer_ref"]))
    items, returns = tidy(items[["order_id", "customer_id", "marketplace_id", "order_day", "value", "quantity",
                                 "delivered_day"]], returns[["customer_id", "order_day", "return_day", "quantity"]])
    return items, returns, refs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("business", help="Name of the business")
    business = parser.parse_args().business

    with get_admin_engine().connect() as connection:
        transaction = connection.begin()
        try:
            found = connection.execute(text("select id from app.organizations where name = :name"),
                                       {"name": business}).scalars().all()
            if len(found) != 1:
                raise SystemExit(f"Found {len(found)} businesses named {business!r}. Expected exactly 1.")
            org = found[0]
            owner = connection.execute(text("select user_id from app.organization_members "
                                            "where organization_id = :org and role = 'owner' limit 1"),
                                       {"org": org}).scalar_one()
            is_demo = connection.execute(text("select exists (select 1 from app.orders where organization_id = :org "
                                              "and data_source = 'synthetic')"), {"org": org}).scalar_one()
            refs_db = dict(connection.execute(text("select id::text, external_customer_ref from app.customers "
                                                   "where organization_id = :org"), {"org": org}).all())
            last_order = connection.execute(text("select max((ordered_at at time zone 'Asia/Kolkata')::date) "
                                                 "from app.orders where organization_id = :org"),
                                            {"org": org}).scalar_one()
            connection.execute(text(f"set local role {APP_ROLE}"))
            connection.execute(text("select set_config('app.user_id', :id, true)"), {"id": str(owner)})
            items, returns = load_activity(connection, org)
        finally:
            transaction.rollback()

    if items.empty or last_order is None:
        raise SystemExit("This business has no customer orders yet.")
    first_day = items["order_day"].min().date()
    snapshots = build(items, returns, first_day, last_order)
    plan = snapshots["plan"]
    if not plan["test"]:
        raise SystemExit("Not enough history for churn snapshots: at least 6 months plus 90 days are needed.")

    print(f"Customer orders from {first_day} to {last_order}. Churn = no order in the next {CHURN_DAYS} days.\n")
    print(f"{'Snapshot':<12} {'Used for':<9} {'Customers':>9} {'Churned':>8} {'Stayed':>7} {'Churn rate':>11}")
    table = pd.concat([snapshots["train"], snapshots["test"]], ignore_index=True)
    for day, rows in table.groupby("snapshot_day"):
        role = "test" if day.date() == plan["test"] else "train"
        churned = int(rows["churned"].sum())
        print(f"{day.date()!s:<12} {role:<9} {len(rows):>9} {churned:>8} {len(rows) - churned:>7} "
              f"{churned / len(rows):>10.1%}")
    now = snapshots["now"]
    print(f"{last_order!s:<12} {'predict':<9} {len(now):>9}  (no label yet: the next {CHURN_DAYS} days are unknown)\n")

    problems = []
    for day in [*plan["train"], plan["test"], last_order]:
        problems += leaks(items, returns, day)
    report(f"No leakage: all {len(plan['train']) + 2} snapshots stay the same when later data is deleted", problems)

    problems = [f"training snapshot {d} sees outcomes up to {d + timedelta(days=CHURN_DAYS)}, after the test day"
                for d in plan["train"] if d + timedelta(days=CHURN_DAYS) >= plan["test"]]
    report("No training outcome reaches the test day", problems)

    test = snapshots["test"]
    small = [name for name, n in (("churned", int(test["churned"].sum())),
                                  ("stayed", int((test["churned"] == 0).sum()))) if n < 100]
    print(f"{'NOTE' if small else 'PASS'}  Test snapshot has at least 100 customers in each class"
          + (f" (too few {', '.join(small)}: the page will show the simple rule instead)" if small else ""))

    if is_demo and DATA_DIR.exists():
        csv_items, csv_returns, refs_csv = from_csv()
        mine = test.assign(ref=test["customer_id"].map(refs_db)).set_index("ref").sort_index()
        theirs = snapshot(csv_items, csv_returns, plan["test"], last_order)
        theirs = theirs.assign(ref=theirs["customer_id"].map(refs_csv)).set_index("ref").sort_index()
        problems = []
        if list(mine.index) != list(theirs.index):
            problems.append(f"customers: database {len(mine)}, CSV {len(theirs)}")
        else:
            for column in [*FEATURES, "churned", "marketplace_id"]:
                a, b = mine[column], theirs[column]
                same = a.equals(b) if column == "marketplace_id" else ((a.astype(float) - b.astype(float)).abs() < 0.01).all()
                if not same:
                    problems.append(f"{column} differs between the database and the CSV files")
        report(f"Test snapshot from the database matches the CSV files ({len(mine)} customers)", problems)

    if failures:
        raise SystemExit(f"\n{failures} check(s) failed. Do not train a model on these snapshots.")
    print("\nAll checks passed. The snapshots are ready for the churn model.")


if __name__ == "__main__":
    main()
