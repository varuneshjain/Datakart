"""Product forecasts: weekly calendar, stockout weeks, qualification and backtests."""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from app.ml import product_forecast as pf


def frames(daily: dict[str, list[float]], first: date, stock: dict[str, list[float]] | None = None) -> dict:
    """Build loader-shaped frames: units per style per day, and in-stock shares."""
    rows, stock_rows = [], []
    for style, values in daily.items():
        for d, units in enumerate(values):
            if units:
                rows.append({"style_code": style, "day": first + timedelta(days=d), "units": float(units)})
    for style, shares in (stock or {}).items():
        for d, share in enumerate(shares):
            stock_rows.append({"style_code": style, "day": first + timedelta(days=d), "in_stock_share": share})
    units = pd.DataFrame(rows, columns=["style_code", "day", "units"])
    stock_frame = pd.DataFrame(stock_rows, columns=["style_code", "day", "in_stock_share"])
    for frame in (units, stock_frame):
        frame["day"] = pd.to_datetime(frame["day"]).astype("datetime64[us]")
    products = pd.DataFrame({"style_code": list(daily), "name": [f"Product {s}" for s in daily],
                             "category": "Jeans"})
    return {"units": units, "stock": stock_frame, "products": products}


def test_weeks_end_on_the_last_day_and_start_at_the_first_sale() -> None:
    first = date(2026, 1, 1)
    data = frames({"A": [1] * 21, "B": [0] * 14 + [2] * 7}, first)

    grid = pf.weekly(data, first, first + timedelta(days=20))

    assert grid.week_ends == [date(2026, 1, 7), date(2026, 1, 14), date(2026, 1, 21)]
    assert grid.units[0].tolist() == [7, 7, 7]
    assert np.isnan(grid.units[1, 0]) and np.isnan(grid.units[1, 1]) and grid.units[1, 2] == 14


def test_stockout_weeks_are_marked_and_filled_from_earlier_weeks() -> None:
    first = date(2026, 1, 1)
    shares = [1.0] * 14 + [0.0] * 7  # sold out for the whole third week
    data = frames({"A": [1] * 14 + [0] * 7}, first, {"A": shares})

    grid = pf.weekly(data, first, first + timedelta(days=20))

    assert grid.stockout[0].tolist() == [False, False, True]
    assert pf.filled(grid.units[0], grid.stockout[0]).tolist() == [7, 7, 7]


def test_qualification_uses_in_stock_weeks_only() -> None:
    units = np.array([2.0] * 25 + [0.0])
    sold_out = np.array([False] * 25 + [True])

    assert not pf.qualifies(units, np.zeros(26, dtype=bool), 25)  # only 25 weeks of history
    assert pf.qualifies(units, sold_out, 26)                      # the zero week was a stockout
    assert pf.average_rate(units, sold_out, 26) == (2.0, 26)
    slow = np.array([1.0, 0.0] * 13)
    assert not pf.qualifies(slow, np.zeros(26, dtype=bool), 26)   # 0.5 a week


def test_boosted_inputs_use_only_earlier_weeks() -> None:
    history = np.arange(1.0, 21.0)
    scale, inputs = pf.anchor_features(history)
    changed = history.copy()
    changed[12:] = 999  # weeks from 12 on must not affect inputs for t <= 12

    scale2, inputs2 = pf.anchor_features(changed)
    t = 12 - pf.AVERAGE_WEEKS
    assert np.allclose(inputs[: t + 1], inputs2[: t + 1]) and np.allclose(scale[: t + 1], scale2[: t + 1])
    assert scale[0] == pf.level(history[:pf.AVERAGE_WEEKS])


def test_boosted_trains_only_on_weeks_before_the_start() -> None:
    rng = np.random.default_rng(2)
    histories = {i: rng.poisson(5, 60).astype(float) for i in range(10)}
    boosted = pf.Boosted(histories, {i: 0 for i in histories})

    assert boosted.target_weeks.max() == 59
    boosted.fit(40)
    assert boosted.model is not None
    assert boosted.predict(0, 40, histories[0][:40]).shape == (pf.WEEKS_AHEAD,)


def test_full_run_labels_slow_sellers_and_gives_ranges() -> None:
    rng = np.random.default_rng(5)
    first = date(2025, 1, 6)
    days = 7 * 70
    daily = {f"FAST{i}": rng.poisson(1.0 + i * 0.3, days).tolist() for i in range(8)}
    daily["SLOW"] = rng.poisson(0.05, days).tolist()

    out = pf.product_forecast(frames(daily, first), first, first + timedelta(days=days - 1))

    by_style = {p["style_code"]: p for p in out["products"]}
    assert out["model"]["tested"]
    assert by_style["SLOW"]["status"] == "insufficient_data" and by_style["SLOW"]["next_4_weeks"] is None
    fast = by_style["FAST7"]
    assert fast["status"] == "forecast" and len(fast["forecast"]) == pf.WEEKS_AHEAD
    nxt = fast["next_4_weeks"]
    assert 0 <= nxt["low"] <= nxt["high"]
    assert out["products"][-1]["status"] == "insufficient_data"
    coverages = [m["coverage"] for m in out["model"]["models"]]
    assert all(0.6 <= c <= 0.97 for c in coverages)
