"""Safety stock, reorder point and stock alerts."""

import math
from datetime import date

import pandas as pd
import pytest

from app.ml import inventory as inv


def product(style: str, weekly_forecast: float | None, average_per_week: float) -> dict:
    return {"style_code": style, "product_name": style, "category": "Jeans",
            "status": "forecast" if weekly_forecast is not None else "insufficient_data",
            "next_4_weeks": None if weekly_forecast is None else {"forecast": weekly_forecast * 4, "low": 0, "high": 0},
            "average_per_week": average_per_week}


def stock(rows: list[tuple[str, str, int]]) -> pd.DataFrame:
    return pd.DataFrame([{"style_code": s, "sku": f"{s}-{size}", "size": size, "colour": "Blue", "on_hand": n,
                          "updated_at": pd.Timestamp("2026-12-01"), "unit_cost": 500.0, "counted": True}
                         for s, size, n in rows])


EMPTY = {"units": pd.DataFrame({"style_code": [], "day": pd.to_datetime([]), "units": []}),
         "stock": pd.DataFrame({"style_code": [], "day": pd.to_datetime([]), "in_stock_share": []})}


def run(products, rows, settings=inv.Settings(), data=EMPTY):
    forecast = {"products": products, "last_week_end": "2026-11-30"}
    return {r["style_code"]: r for r in inv.plan(forecast, data, stock(rows), date(2026, 11, 30), settings)["products"]}


def test_service_level_factor() -> None:
    assert inv.Settings(service_level=95).z == pytest.approx(1.645, abs=0.001)
    assert inv.Settings(service_level=99).z == pytest.approx(2.326, abs=0.001)


def test_safety_stock_and_reorder_point_follow_the_formula() -> None:
    # 2 a day, no daily spread (no history given), lead time 10 ± 3 days, 95%.
    settings = inv.Settings(lead_time_days=10, lead_time_sd_days=3)
    row = run([product("A", 14, 14)], [("A", "M", 100)], settings)["A"]

    safety = settings.z * math.sqrt(10 * 0 + 2 ** 2 * 3 ** 2)
    assert row["safety_stock"] == math.ceil(safety)            # 1.645 × 6 = 9.87 → 10
    assert row["reorder_point"] == math.ceil(2 * 10 + safety)  # 29.87 → 30
    assert row["days_of_cover"] == 50.0


def test_alerts() -> None:
    rows = run(
        [product("OUT", 7, 7), product("LOW", 7, 7), product("FAT", 7, 7), product("OK", 7, 7),
         product("DEAD", None, 0)],
        [("OUT", "M", 0), ("LOW", "M", 20), ("FAT", "M", 200), ("OK", "M", 60), ("DEAD", "M", 5)],
    )
    assert rows["OUT"]["status"] == "out_of_stock"
    assert rows["LOW"]["status"] == "reorder" and rows["LOW"]["runs_out_before_restock"] is False
    assert rows["LOW"]["suggested_order"] == math.ceil(rows["LOW"]["reorder_point"] + 28 - 20)
    assert rows["FAT"]["status"] == "overstock" and rows["FAT"]["excess_units"] == 200 - 90
    assert rows["FAT"]["excess_value"] == 110 * 500
    assert rows["OK"]["status"] == "ok"
    assert rows["DEAD"]["status"] == "overstock" and rows["DEAD"]["days_of_cover"] is None  # no sales at all


def test_slow_sellers_get_a_minimum_stock_level() -> None:
    row = run([product("SLOW", None, 0.7)], [("SLOW", "M", 1)], inv.Settings(lead_time_days=14))["SLOW"]

    assert row["method"] == "minimum" and row["safety_stock"] is None
    assert row["reorder_point"] == math.ceil(2 * 0.1 * 14)  # 2.8 → 3
    assert row["status"] == "reorder"


def test_a_size_out_of_stock_is_listed_even_when_the_product_has_stock() -> None:
    rows = run([product("A", 7, 7)], [("A", "S", 0), ("A", "M", 40), ("A", "L", 30)])

    assert rows["A"]["variants_out"] == ["S Blue"]
    assert rows["A"]["on_hand"] == 70


def test_daily_spread_leaves_out_stockout_days() -> None:
    days = pd.date_range(end="2026-11-30", periods=inv.DEMAND_DAYS, freq="D")
    sold_out = 5
    units = pd.DataFrame({"style_code": "A", "day": days,
                          "units": [2.0] * (len(days) - sold_out) + [0.0] * sold_out})
    shares = pd.DataFrame({"style_code": "A", "day": days,
                           "in_stock_share": [1.0] * (len(days) - sold_out) + [0.0] * sold_out})

    with_stock = inv.daily_spread({"units": units, "stock": shares}, date(2026, 11, 30))
    without = inv.daily_spread({"units": units, "stock": shares.iloc[:0]}, date(2026, 11, 30))

    assert with_stock["A"] == 0  # 2 a day on every in-stock day: no spread
    assert without["A"] > 0      # the sold-out zero days would look like low demand


def test_overstock_needs_at_least_one_whole_extra_unit() -> None:
    # 0.18 a day × 90 days = 16.2 → 17 units are needed, so 17 on hand is not overstock, 18 is.
    rows = run([product("EDGE", 1.26, 1.26), product("OVER", 1.26, 1.26)], [("EDGE", "M", 17), ("OVER", "M", 18)])

    assert rows["EDGE"]["status"] == "ok"
    assert rows["OVER"]["status"] == "overstock" and rows["OVER"]["excess_units"] == 1
