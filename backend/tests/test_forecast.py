"""Demand forecasts: models, backtests without future data, model choice and ranges."""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from app.ml import forecast as f


def result(wape: float, mase: float) -> dict:
    return {"wape": wape, "mase": mase}


def test_baselines() -> None:
    history = np.arange(1.0, 36.0)  # 1 .. 35

    assert np.allclose(f.moving_average(history, 3), history[-28:].mean())
    assert list(f.seasonal_naive(history, 9)) == [29, 30, 31, 32, 33, 34, 35, 29, 30]


def test_tsb_handles_days_with_no_sales() -> None:
    assert list(f.tsb(np.zeros(60), 3)) == [0, 0, 0]
    assert np.allclose(f.tsb(np.full(200, 4.0), 2), 4.0)
    # One sale of 6 units every third day settles near 2 units a day.
    intermittent = np.tile([6.0, 0.0, 0.0], 200)
    assert abs(f.tsb(intermittent, 1)[0] - 2.0) < 0.3


def test_backtests_only_see_days_before_each_start() -> None:
    series = np.arange(400, dtype=float)
    seen = []

    def spy(history, h):
        seen.append(len(history))
        assert history[-1] == len(history) - 1  # exactly the days before the start, nothing later
        return np.zeros(h)

    starts = f.fold_starts(len(series))
    f.backtest(series, f.Model("spy", "Spy", "baseline", spy), starts)

    assert seen == starts
    assert starts[-1] + f.HORIZON == len(series)
    assert starts[0] >= f.MIN_TRAIN
    assert len(starts) <= f.MAX_FOLDS


def test_candidate_is_used_only_if_clearly_better() -> None:
    base = {"moving_average": result(0.40, 1.2), "seasonal_naive": result(0.50, 1.5)}

    slightly = {**base, "exponential_smoothing": result(0.395, 1.1), "tsb": result(0.45, 1.3)}
    clearly = {**base, "exponential_smoothing": result(0.37, 1.1), "tsb": result(0.45, 1.3)}
    worse_mase = {**base, "exponential_smoothing": result(0.37, 1.3), "tsb": result(0.45, 1.3)}

    assert f.choose(slightly)[0] == "moving_average"
    assert f.choose(clearly)[0] == "exponential_smoothing"
    assert f.choose(worse_mase)[0] == "moving_average"


def test_weekday_pattern_is_found_only_when_real() -> None:
    rng = np.random.default_rng(3)
    growing = np.linspace(5, 40, 300)

    assert not f.has_weekday_pattern(rng.poisson(growing).astype(float))
    weekend = growing * np.tile([1, 1, 1, 1, 1, 1.6, 1.6], 50)[:300]
    assert f.has_weekday_pattern(rng.poisson(weekend).astype(float))


def test_ranges_hold_about_80_percent_of_actual_values() -> None:
    rng = np.random.default_rng(7)
    series = rng.poisson(20, 500).astype(float)
    model = next(m for m in f.MODELS if m.key == "moving_average")

    coverage = f.backtest(series, model, f.fold_starts(len(series)))["coverage"]

    assert 0.7 <= coverage <= 0.9


def test_ranges_grow_with_the_business() -> None:
    """Errors are scaled by the level before each start, so a business that grew tenfold
    does not get the narrow ranges learnt when it was small."""
    rng = np.random.default_rng(11)
    series = pd.Series(rng.poisson(np.linspace(3, 30, 500)).astype(float),
                       index=pd.date_range("2025-01-01", periods=500, freq="D"))

    out = f.forecast_series(series)

    widths = [day["high"] - day["low"] for day in out["forecast"]]
    assert out["status"] == "tested"
    assert min(widths) > 5  # daily demand near 30 cannot be known within a few units
    assert all(day["low"] >= 0 for day in out["forecast"])
    assert out["next_30_days"]["low"] <= out["next_30_days"]["high"]


def test_short_history_is_labelled_untested() -> None:
    series = pd.Series(np.full(100, 3.0), index=pd.date_range("2026-01-01", periods=100, freq="D"))

    out = f.forecast_series(series)

    assert out["status"] == "not_tested"
    assert out["models"] == []
    assert out["forecast"][0]["low"] is None
    assert out["next_30_days"]["forecast"] == 90.0


def test_daily_series_fills_missing_days_and_filters_category() -> None:
    demand = pd.DataFrame({
        "day": pd.to_datetime(["2026-01-01", "2026-01-03", "2026-01-03"]),
        "category": ["Jeans", "Jeans", "Kurtas"],
        "units": [2.0, 1.0, 5.0],
        "value": [1000.0, 500.0, 4000.0],
    })

    total = f.daily_series(demand, date(2026, 1, 1), date(2026, 1, 4), "units")
    jeans = f.daily_series(demand, date(2026, 1, 1), date(2026, 1, 4), "value", "Jeans")

    assert total.tolist() == [2, 0, 6, 0]
    assert jeans.tolist() == [1000, 0, 500, 0]


def test_cache_key_changes_when_any_day_changes() -> None:
    days = [date(2026, 1, 1) + timedelta(days=d) for d in range(3)]
    demand = pd.DataFrame({"day": pd.to_datetime(days), "category": "Jeans",
                           "units": [1.0, 2.0, 3.0], "value": [10.0, 20.0, 30.0]})
    changed = demand.copy()
    changed.loc[1, "units"] = 4.0

    assert f.data_key(demand) == f.data_key(demand.sample(frac=1, random_state=1))
    assert f.data_key(demand) != f.data_key(changed)
