"""The churn model's choice, display gate and reasons."""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from app.ml.churn import (
    MIN_PER_CLASS, choose, describe, risk_level, rule_level, top_decile_lift, train_and_score)
from app.ml.snapshots import FEATURES

GOOD = {"pr_auc": 0.95, "roc_auc": 0.90, "brier": 0.12, "top_decile_lift": 1.4}
RULE = {"pr_auc": 0.90, "roc_auc": 0.85, "brier": 0.14, "top_decile_lift": 1.3}
ENOUGH = {"churned": 600, "stayed": 280}


def test_top_decile_lift() -> None:
    labels = np.array([1] * 10 + [0] * 90)
    scores = np.linspace(1, 0, 100)  # the ten churners have the highest scores

    assert top_decile_lift(labels, scores) == 10.0


def test_logistic_regression_is_kept_unless_forest_is_clearly_better() -> None:
    slightly = {**GOOD, "pr_auc": 0.96, "brier": 0.11}
    clearly = {**GOOD, "pr_auc": 0.98, "brier": 0.10}

    assert choose({"logistic_regression": GOOD, "random_forest": slightly}, RULE, ENOUGH)[0] == "logistic_regression"
    assert choose({"logistic_regression": GOOD, "random_forest": clearly}, RULE, ENOUGH)[0] == "random_forest"


def test_gate_closes_when_the_model_does_not_beat_the_rule() -> None:
    weak = {**GOOD, "pr_auc": 0.905}

    chosen, shown, why = choose({"logistic_regression": weak, "random_forest": weak}, RULE, ENOUGH)

    assert not shown
    assert "simple rule" in why


def test_gate_closes_with_too_few_customers_in_a_class() -> None:
    _, shown, why = choose({"logistic_regression": GOOD, "random_forest": GOOD}, RULE,
                           {"churned": 600, "stayed": MIN_PER_CLASS - 1})

    assert not shown
    assert "fewer than 100" in why


def test_levels() -> None:
    assert [risk_level(p) for p in (0.9, 0.7, 0.5, 0.39)] == ["High", "High", "Medium", "Low"]
    assert [rule_level(d) for d in (200, 121, 120, 61, 60)] == ["High", "High", "Medium", "Medium", "Low"]


def test_reasons_read_plainly() -> None:
    row = pd.Series({"recency_days": 187, "orders_90": 0, "orders_365": 2, "return_rate_365": 0.4,
                     "average_order_value_365": 1450.0})

    assert describe("recency_days", row) == "No order for 187 days"
    assert describe("orders_90", row) == "No orders in the last 90 days"
    assert describe("return_rate_365", row) == "Returned 40% of delivered units"
    assert describe("average_order_value_365", row) == "Average order ₹1,450"


def fake_snapshots(customers: int, seed: int = 0) -> dict:
    """Customers whose churn mostly follows days since the last order."""
    rng = np.random.default_rng(seed)

    def rows(day: date) -> pd.DataFrame:
        recency = rng.integers(0, 400, customers)
        frame = pd.DataFrame({name: rng.integers(0, 5, customers).astype(float) for name in FEATURES})
        frame["recency_days"] = recency
        frame["return_rate_365"] = rng.random(customers) * 0.3
        frame.insert(0, "marketplace_id", rng.choice(["amazon", "myntra"], customers))
        frame.insert(0, "customer_id", [f"c{i}" for i in range(customers)])
        frame.insert(0, "snapshot_day", pd.Timestamp(day))
        frame["churned"] = (rng.random(customers) < 1 / (1 + np.exp(-(recency - 150) / 40))).astype(int)
        return frame

    train_days = [date(2026, 1, 31), date(2026, 2, 28)]
    return {"plan": {"train": train_days, "test": date(2026, 5, 31)},
            "train": pd.concat([rows(d) for d in train_days], ignore_index=True),
            "test": rows(date(2026, 5, 31)), "now": rows(date(2026, 8, 31)).assign(churned=pd.NA)}


def test_model_is_shown_and_gives_reasons_when_it_works() -> None:
    result = train_and_score(fake_snapshots(600))

    assert result["shown"]
    scored = result["scored"]
    # Long gone and at high risk: the days since the last order must be among the reasons.
    long_gone = scored[(scored["level"] == "High") & (scored["recency_days"] > 300)]
    assert len(long_gone) > 0
    assert all(any(r.startswith("No order for") for r in reasons) for reasons in long_gone["reasons"])
    # Low risk needs no reasons.
    assert scored.loc[scored["level"] == "Low", "reasons"].map(len).eq(0).all()


def test_small_test_shows_only_the_simple_rule() -> None:
    result = train_and_score(fake_snapshots(120))

    assert not result["shown"]
    assert result["scored"]["probability"].isna().all()
    assert set(result["scored"]["level"]) <= {"High", "Medium", "Low"}


def test_no_model_without_both_classes() -> None:
    snapshots = fake_snapshots(200)
    snapshots["test"]["churned"] = 1

    assert train_and_score(snapshots) is None


def test_plan_dates_are_returned() -> None:
    result = train_and_score(fake_snapshots(600))

    assert result["plan"] == {"train": ["2026-01-31", "2026-02-28"], "test": "2026-05-31"}
    assert date.fromisoformat(result["plan"]["test"]) - timedelta(days=90) > date(2026, 2, 28)
