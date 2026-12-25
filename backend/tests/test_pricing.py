"""Break-even price, statuses and price sensitivity."""

import numpy as np
import pandas as pd
import pytest

from app.analytics import pricing as pr


def sums(**overrides) -> dict:
    """One product's period sums: 20 units at ₹1,000 (list ₹1,500), 10% refunded, 5% GST, 15% commission."""
    row = {"units": 20, "revenue": 20_000, "list_value": 30_000, "returns_value": 2_000, "rto_value": 0,
           "gst": 18_000 * 5 / 105, "product_cost": 7_000, "items_without_cost": 0, "commission": 3_000,
           "other_costs": 2_000, "lowest_price": 900, "highest_price": 1_100}
    row.update(overrides)
    return row


def profit_at(row: dict, price: float) -> float:
    """Profit if every price were scaled to `price`, with the same shares for returns, GST and commission."""
    factor = price / (row["revenue"] / row["units"])
    scaled = {k: row[k] * factor for k in ("revenue", "returns_value", "rto_value", "gst", "commission")}
    net_sales = scaled["revenue"] - scaled["returns_value"] - scaled["rto_value"] - scaled["gst"]
    return net_sales - scaled["commission"] - row["product_cost"] - row["other_costs"]


def test_profit_at_the_current_price_matches_the_sales_definitions() -> None:
    out = pr.economics(sums())

    net_sales = 20_000 - 2_000 - 18_000 * 5 / 105
    assert out["net_sales"] == pytest.approx(net_sales, abs=0.01)
    assert out["profit"] == pytest.approx(net_sales - 3_000 - 7_000 - 2_000, abs=0.01)
    assert out["average_price"] == 1_000 and out["list_price"] == 1_500 and out["discount"] == pytest.approx(1 / 3, abs=1e-4)


def test_break_even_price_leaves_no_profit() -> None:
    row = sums()
    out = pr.economics(row)

    assert profit_at(row, out["break_even_price"]) == pytest.approx(0, abs=0.5)
    assert out["headroom"] == pytest.approx(1 - out["break_even_price"] / 1_000, abs=1e-4)
    assert out["max_discount"] == pytest.approx(1 - out["break_even_price"] / 1_500, abs=1e-4)
    assert out["status"] == "ok"


def test_statuses() -> None:
    # Each rupee of price leaves (18,000 − 857.14 − 3,000) ÷ 20,000 = 0.707 after GST, returns and commission.
    # Cost 13,000 + 2,000 = 750 a unit → break-even 1,061, above the 1,000 price.
    assert pr.economics(sums(product_cost=13_000))["status"] == "below_break_even"
    # Cost 11,000 + 2,000 = 650 a unit → break-even 919: the price can fall only 8%.
    assert pr.economics(sums(product_cost=11_000))["status"] == "thin"
    assert pr.economics(sums(units=5, revenue=5_000))["status"] == "too_few_sales"
    assert pr.economics(sums(items_without_cost=1))["status"] == "cost_missing"
    assert pr.economics(sums(commission=19_000))["status"] == "never_profitable"


def weekly(elasticity: float, levels: list[float], weeks: int = 52, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for week in range(weeks):
        share = levels[week % len(levels)]
        units = rng.poisson(10 * share ** elasticity)
        rows.append({"style_code": "A", "category": "Jeans", "week": week, "units": float(units),
                     "value": units * 1000 * share, "list_value": units * 1000.0})
        rows.append({"style_code": "B", "category": "Jeans", "week": week, "units": float(rng.poisson(20)),
                     "value": 1.0, "list_value": 1.0})
    return pd.DataFrame(rows)


def test_sensitivity_recovers_a_known_effect() -> None:
    out = pr.sensitivity(weekly(-2.0, [0.6, 0.7, 0.8, 0.9]), "A", 52)

    assert out["status"] == "clear" and out["price_levels"] == 4
    assert out["low"] < -2.0 < out["high"]


def test_no_effect_is_called_unclear_and_one_price_is_not_enough() -> None:
    assert pr.sensitivity(weekly(0.0, [0.6, 0.7, 0.8, 0.9], seed=3), "A", 52)["status"] == "unclear"
    assert pr.sensitivity(weekly(-2.0, [0.7, 0.7]), "A", 52)["status"] == "not_enough_data"
