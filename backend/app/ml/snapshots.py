"""Monthly customer snapshots for the churn model, built so nothing from the future leaks in.

A snapshot looks at every customer on one day S (a month's last day):
- Features use only what was known on S: orders placed on or before S, deliveries
  made on or before S, and returns received on or before S. An item's final status
  (returned, cancelled, RTO) is not even loaded, because on S it was often not known yet.
- The label is 1 (churned) if the customer placed no order in the 90 days after S.

Only customer orders count. Blinkit and Zepto purchase orders have no customer.
Definitions are in docs/METRICS.md (section "Churn snapshots").
"""

from datetime import date, timedelta

import pandas as pd
from sqlalchemy import text

CHURN_DAYS = 90
# A customer needs this much history in the data before the first snapshot.
HISTORY_DAYS = 180
FEATURES = [
    "recency_days", "tenure_days", "orders_30", "orders_90", "orders_365", "orders_ever",
    "spend_90", "spend_365", "average_order_value_365", "average_days_between_orders",
    "delivered_units_365", "returned_units_365", "return_rate_365",
]

# One row per item of a customer order: what was ordered, when, and when it was delivered.
ITEMS = """
select o.id::text as order_id, o.customer_id::text as customer_id, o.marketplace_id,
       (o.ordered_at at time zone 'Asia/Kolkata')::date as order_day,
       i.quantity * i.unit_selling_price as value,
       i.quantity,
       (i.delivered_at at time zone 'Asia/Kolkata')::date as delivered_day
from app.orders o
join app.order_items i on i.organization_id = o.organization_id and i.order_id = o.id
where o.organization_id = :org and o.order_type = 'consumer' and o.customer_id is not null
"""

# One row per return, with the day its order was placed and the day it came back.
RETURNS = """
select o.customer_id::text as customer_id,
       (o.ordered_at at time zone 'Asia/Kolkata')::date as order_day,
       (r.returned_at at time zone 'Asia/Kolkata')::date as return_day,
       r.quantity
from app.returns r
join app.order_items i on i.organization_id = r.organization_id and i.id = r.order_item_id
join app.orders o on o.organization_id = i.organization_id and o.id = i.order_id
where r.organization_id = :org and o.order_type = 'consumer' and o.customer_id is not null
"""


def load_activity(session, organization_id) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Customer order items and returns of one business, as the signed-in user may see them."""
    params = {"org": organization_id}
    items = pd.DataFrame(session.execute(text(ITEMS), params).mappings().all(),
                         columns=["order_id", "customer_id", "marketplace_id", "order_day", "value",
                                  "quantity", "delivered_day"])
    returns = pd.DataFrame(session.execute(text(RETURNS), params).mappings().all(),
                           columns=["customer_id", "order_day", "return_day", "quantity"])
    return tidy(items, returns)


def tidy(items: pd.DataFrame, returns: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Same column types whatever the source (database or CSV)."""
    items = items.copy()
    returns = returns.copy()
    for frame, columns in ((items, ["order_day", "delivered_day"]), (returns, ["order_day", "return_day"])):
        for column in columns:
            frame[column] = pd.to_datetime(frame[column]).astype("datetime64[us]")
    items["value"] = items["value"].astype(float)
    items["quantity"] = items["quantity"].astype(int)
    returns["quantity"] = returns["quantity"].astype(int)
    return items, returns


def known_on(items: pd.DataFrame, returns: pd.DataFrame, day: date) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Only what could be known at the end of `day`: later orders and returns removed, later deliveries unknown."""
    cut = pd.Timestamp(day)
    items = items[items["order_day"] <= cut].copy()
    items.loc[items["delivered_day"] > cut, "delivered_day"] = pd.NaT
    returns = returns[returns["return_day"] <= cut].copy()
    return items, returns


def features_on(items: pd.DataFrame, returns: pd.DataFrame, day: date) -> pd.DataFrame:
    """One row per customer with at least one order on or before `day`.

    Every part filters by its own date, so later data cannot change the result.
    leaks() checks that by deleting everything after `day` and comparing.
    """
    cut = pd.Timestamp(day)
    items = items[items["order_day"] <= cut]
    returns = returns[returns["return_day"] <= cut]
    if items.empty:
        return pd.DataFrame(columns=["customer_id", "marketplace_id", *FEATURES])

    orders = items.groupby("order_id").agg(customer_id=("customer_id", "first"),
                                           marketplace_id=("marketplace_id", "first"),
                                           order_day=("order_day", "first"), value=("value", "sum"))
    age = (cut - orders["order_day"]).dt.days
    per = orders.groupby("customer_id")
    out = pd.DataFrame({
        "marketplace_id": per["marketplace_id"].first(),
        "recency_days": (cut - per["order_day"].max()).dt.days,
        "tenure_days": (cut - per["order_day"].min()).dt.days,
        "orders_ever": per.size(),
    })
    for days in (30, 90, 365):
        recent = orders[age < days].groupby("customer_id")
        out[f"orders_{days}"] = recent.size()
        if days in (90, 365):
            out[f"spend_{days}"] = recent["value"].sum()
    out = out.fillna({"orders_30": 0, "orders_90": 0, "orders_365": 0, "spend_90": 0.0, "spend_365": 0.0})
    out["average_order_value_365"] = (out["spend_365"] / out["orders_365"]).where(out["orders_365"] > 0, 0.0)
    out["average_days_between_orders"] = (out["tenure_days"] / (out["orders_ever"] - 1)).where(
        out["orders_ever"] > 1, out["tenure_days"])

    year = items[(cut - items["order_day"]).dt.days < 365]
    delivered = year[year["delivered_day"] <= cut].groupby("customer_id")["quantity"].sum()
    returned = returns[(cut - returns["order_day"]).dt.days < 365].groupby("customer_id")["quantity"].sum()
    out["delivered_units_365"] = delivered.reindex(out.index).fillna(0)
    out["returned_units_365"] = returned.reindex(out.index).fillna(0)
    out["return_rate_365"] = (out["returned_units_365"] / out["delivered_units_365"]).where(
        out["delivered_units_365"] > 0, 0.0).clip(upper=1.0)

    for column in ("recency_days", "tenure_days", "orders_30", "orders_90", "orders_365", "orders_ever",
                   "delivered_units_365", "returned_units_365"):
        out[column] = out[column].astype(int)
    return out.reset_index()[["customer_id", "marketplace_id", *FEATURES]].sort_values("customer_id",
                                                                                     ignore_index=True)


def labels_after(items: pd.DataFrame, day: date) -> pd.Series:
    """Customers who placed at least one order in the 90 days after `day` (True), indexed by customer."""
    start, end = pd.Timestamp(day), pd.Timestamp(day + timedelta(days=CHURN_DAYS))
    window = items[(items["order_day"] > start) & (items["order_day"] <= end)]
    return pd.Series(True, index=pd.Index(window["customer_id"].unique(), name="customer_id"))


def snapshot(items: pd.DataFrame, returns: pd.DataFrame, day: date, last_day: date) -> pd.DataFrame:
    """Features on `day`, plus `churned` (1 or 0) when the 90 days after it are all inside the data."""
    rows = features_on(items, returns, day)
    rows.insert(0, "snapshot_day", pd.Timestamp(day))
    if day + timedelta(days=CHURN_DAYS) <= last_day:
        came_back = labels_after(items, day)
        rows["churned"] = (~rows["customer_id"].isin(came_back.index)).astype(int)
    else:
        rows["churned"] = pd.NA
    return rows


def month_ends(first: date, last: date) -> list[date]:
    days = []
    month = date(first.year, first.month, 1)
    while month <= last:
        following = date(month.year + month.month // 12, month.month % 12 + 1, 1)
        end = following - timedelta(days=1)
        if first <= end <= last:
            days.append(end)
        month = following
    return days


def plan_snapshots(first_day: date, last_day: date) -> dict:
    """Which month ends are used, and for what.

    - Test: the last month end whose 90 following days are all in the data.
    - Train: earlier month ends whose 90 following days end before the test day,
      so no training outcome overlaps the test period.
    - Every snapshot needs HISTORY_DAYS of data before it.
    """
    usable = month_ends(first_day + timedelta(days=HISTORY_DAYS), last_day - timedelta(days=CHURN_DAYS))
    if len(usable) < 2:
        return {"train": [], "test": None}
    test = usable[-1]
    train = [d for d in usable if d + timedelta(days=CHURN_DAYS) < test]
    return {"train": train, "test": test}


def build(items: pd.DataFrame, returns: pd.DataFrame, first_day: date, last_day: date) -> dict:
    """All training snapshots, the test snapshot, and the snapshot on the last day (no label yet)."""
    plan = plan_snapshots(first_day, last_day)
    train = [snapshot(items, returns, d, last_day) for d in plan["train"]]
    return {
        "plan": plan,
        "train": pd.concat(train, ignore_index=True) if train else None,
        "test": snapshot(items, returns, plan["test"], last_day) if plan["test"] else None,
        "now": snapshot(items, returns, last_day, last_day),
    }


def leaks(items: pd.DataFrame, returns: pd.DataFrame, day: date, features=features_on) -> list[str]:
    """Features on `day` must not change when everything after `day` is deleted. Returns the problems found."""
    full = features(items, returns, day)
    cut_items, cut_returns = known_on(items, returns, day)
    truncated = features(cut_items, cut_returns, day)
    if list(full["customer_id"]) != list(truncated["customer_id"]):
        return [f"{day}: the customers differ when later data is removed"]
    problems = []
    for column in FEATURES:
        if not full[column].astype(float).equals(truncated[column].astype(float)):
            problems.append(f"{day}: {column} changes when later data is removed")
    return problems
