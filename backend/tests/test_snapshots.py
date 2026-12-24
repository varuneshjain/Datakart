"""The churn snapshots must use only what was known on the snapshot day."""

from datetime import date, timedelta

import pandas as pd

from app.ml.snapshots import (
    CHURN_DAYS, features_on, known_on, leaks, plan_snapshots, snapshot, tidy)

S = date(2026, 3, 31)


def frames(items: list[tuple], returns: list[tuple] = ()) -> tuple[pd.DataFrame, pd.DataFrame]:
    """items: (order, customer, order day, value, delivered day or None); returns: (customer, order day, return day, units)."""
    item_rows = pd.DataFrame(
        [{"order_id": o, "customer_id": c, "marketplace_id": "myntra", "order_day": d, "value": v,
          "quantity": 1, "delivered_day": delivered} for o, c, d, v, delivered in items],
        columns=["order_id", "customer_id", "marketplace_id", "order_day", "value", "quantity", "delivered_day"])
    return_rows = pd.DataFrame([{"customer_id": c, "order_day": d, "return_day": r, "quantity": q}
                                for c, d, r, q in returns],
                               columns=["customer_id", "order_day", "return_day", "quantity"])
    return tidy(item_rows, return_rows)


def day(offset: int) -> date:
    return S + timedelta(days=offset)


def test_features_do_not_change_when_later_data_is_deleted() -> None:
    items, returns = frames(
        [("o1", "a", day(-100), 1000, day(-95)), ("o2", "a", day(-10), 500, day(5)), ("o3", "a", day(20), 900, None),
         ("o4", "b", day(-200), 700, day(-190))],
        [("a", day(-10), day(30), 1), ("b", day(-200), day(-180), 1)],
    )

    assert leaks(items, returns, S) == []


def test_future_data_of_any_size_changes_nothing() -> None:
    items, returns = frames([("o1", "a", day(-40), 1000, day(-35))])
    more_items, more_returns = frames(
        [("o1", "a", day(-40), 1000, day(-35))] + [(f"f{i}", "a", day(i + 1), 5000, day(i + 3)) for i in range(50)],
        [("a", day(-40), day(10), 1)],
    )

    assert features_on(items, returns, S).equals(features_on(more_items, more_returns, S))


def test_a_leaky_feature_is_caught() -> None:
    items, returns = frames([("o1", "a", day(-40), 1000, None), ("o2", "a", day(10), 1000, None)])

    def peeks_ahead(items, returns, on):
        return features_on(items, returns, on + timedelta(days=30))

    assert leaks(items, returns, S, features=peeks_ahead)


def test_deliveries_and_returns_count_only_once_they_happened() -> None:
    items, returns = frames([("o1", "a", day(-20), 1000, day(2)), ("o2", "a", day(-30), 800, day(-25))],
                            [("a", day(-30), day(1), 1)])

    row = features_on(items, returns, S).iloc[0]

    assert row["delivered_units_365"] == 1  # o1 arrives after S
    assert row["returned_units_365"] == 0  # the return arrives after S


def test_churn_label_looks_at_the_next_90_days_only() -> None:
    items, returns = frames([
        ("o1", "back", day(-5), 100, None), ("o2", "back", day(CHURN_DAYS), 100, None),
        ("o3", "gone", day(-5), 100, None), ("o4", "gone", day(CHURN_DAYS + 1), 100, None),
        ("o5", "today", day(0), 100, None),
    ])

    rows = snapshot(items, returns, S, day(CHURN_DAYS + 30)).set_index("customer_id")

    assert rows.loc["back", "churned"] == 0
    assert rows.loc["gone", "churned"] == 1
    assert rows.loc["today", "churned"] == 1  # an order on S itself is history, not the future


def test_no_label_when_the_90_days_are_not_in_the_data() -> None:
    items, returns = frames([("o1", "a", day(-5), 100, None)])

    assert snapshot(items, returns, S, day(CHURN_DAYS - 1))["churned"].isna().all()


def test_snapshot_plan_matches_the_project_plan() -> None:
    plan = plan_snapshots(date(2025, 6, 1), date(2026, 11, 30))

    assert plan["train"][0] == date(2025, 11, 30)
    assert plan["train"][-1] == date(2026, 5, 31)
    assert plan["test"] == date(2026, 8, 31)
    # No training outcome reaches the test day.
    assert all(d + timedelta(days=CHURN_DAYS) < plan["test"] for d in plan["train"])


def test_known_on_hides_later_deliveries() -> None:
    items, returns = frames([("o1", "a", day(-3), 100, day(4))], [("a", day(-3), day(9), 1)])

    cut_items, cut_returns = known_on(items, returns, S)

    assert cut_items["delivered_day"].isna().all()
    assert cut_returns.empty
