"""Daily demand forecasts for the whole business and for each category, tested with rolling backtests.

What is forecast: customer demand per day, as units and as order value (₹, GST included,
before returns). Cancelled items are left out. Blinkit and Zepto purchase orders are left out
too: they are bulk and irregular, so they say little about day-to-day demand.

How a model is chosen (docs/METRICS.md, section "Demand forecast"):
1. Two baselines (28-day average, same day last week) and two candidates
   (exponential smoothing with a damped trend, TSB) forecast the next 30 days from
   several earlier start days ("folds"), using only the data before each start day.
2. Each model's errors are measured against what really happened: WAPE, MASE and how
   often its 80% range held the actual value.
3. A candidate is used only if it clearly beats the best baseline. Otherwise the best
   baseline is used.
4. The 80% range comes from the chosen model's own past errors, not from an assumption.

18 months is less than two yearly cycles, so no model here claims to know the yearly season.
"""

import warnings
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import text

HORIZON = 30          # days forecast
STEP = 14             # days between backtest start days
MAX_FOLDS = 12
MIN_FOLDS = 6         # fewer backtests than this and no model is tested
MIN_TRAIN = 180       # days of history before the earliest backtest start day
EARLIER_FOLDS = 4     # folds whose errors build the range used to check a later fold
LOW, HIGH = 0.1, 0.9  # an 80% range
AVERAGE_DAYS = 28
WEEK = 7
# A candidate must beat the best baseline's WAPE by this much (and its MASE at all).
CLEARLY_BETTER_WAPE = 0.01
HISTORY_SHOWN = 120   # days of actual demand returned for the chart
FIT_DAYS = 365        # exponential smoothing is fitted on at most the last year
# A weekly pattern is modelled only if, over the last WEEKDAY_WEEKS weeks, weekdays differ
# by more than chance would explain (Kruskal-Wallis test, p below WEEKDAY_P).
WEEKDAY_WEEKS = 16
WEEKDAY_P = 0.01
MEASURES = ("units", "value")

DEMAND = """
select (o.ordered_at at time zone 'Asia/Kolkata')::date as day,
       c.name as category,
       sum(i.quantity) as units,
       sum(i.quantity * i.unit_selling_price) as value
from app.orders o
join app.order_items i on i.organization_id = o.organization_id and i.order_id = o.id
join app.product_variants v on v.organization_id = i.organization_id and v.id = i.variant_id
join app.products p on p.organization_id = v.organization_id and p.id = v.product_id
join app.categories c on c.organization_id = p.organization_id and c.id = p.category_id
where o.organization_id = :org
  and o.order_type = 'consumer'
  and i.status <> 'cancelled'
  and (cast(:marketplace as text) is null or o.marketplace_id = :marketplace)
group by 1, 2
"""


def load_demand(session, organization_id, marketplace: str | None = None) -> pd.DataFrame:
    """Units and order value per day and category, as the signed-in user may see them."""
    rows = session.execute(text(DEMAND), {"org": organization_id, "marketplace": marketplace}).mappings().all()
    frame = pd.DataFrame(rows, columns=["day", "category", "units", "value"])
    frame["day"] = pd.to_datetime(frame["day"]).astype("datetime64[us]")
    frame["units"] = frame["units"].astype(float)
    frame["value"] = frame["value"].astype(float)
    return frame


def daily_series(demand: pd.DataFrame, first_day: date, last_day: date, measure: str,
                 category: str | None = None) -> pd.Series:
    """One value per day from first_day to last_day; days with no orders are 0."""
    part = demand if category is None else demand[demand["category"] == category]
    days = pd.date_range(first_day, last_day, freq="D")
    return part.groupby("day")[measure].sum().reindex(days, fill_value=0.0).astype(float)


# ---------- Models. Each takes the history (oldest first) and returns `h` daily forecasts. ----------

def moving_average(history: np.ndarray, h: int) -> np.ndarray:
    return np.full(h, history[-AVERAGE_DAYS:].mean())


def seasonal_naive(history: np.ndarray, h: int) -> np.ndarray:
    last_week = history[-WEEK:]
    return np.tile(last_week, h // WEEK + 1)[:h]


def tsb(history: np.ndarray, h: int, alpha: float = 0.1, beta: float = 0.1) -> np.ndarray:
    """Teunter-Syntetos-Babai: smooths the chance of a sale on a day and the size of a sale
    separately, so long runs of zero days pull the forecast down instead of being ignored."""
    sold = history > 0
    if not sold.any():
        return np.zeros(h)
    size = history[sold][0]
    chance = sold[: max(1, WEEK * 4)].mean()
    for value, was_sold in zip(history, sold):
        chance += beta * (float(was_sold) - chance)
        if was_sold:
            size += alpha * (value - size)
    return np.full(h, chance * size)


def has_weekday_pattern(history: np.ndarray) -> bool:
    """True if some weekdays sell more than others in recent weeks, beyond what chance explains.
    Each week is divided by its own average first, so growth over the weeks is not mistaken
    for a weekday effect."""
    from scipy.stats import kruskal

    days = WEEK * WEEKDAY_WEEKS
    if len(history) < days:
        return False
    weeks = history[-days:].reshape(WEEKDAY_WEEKS, WEEK)
    averages = weeks.mean(axis=1, keepdims=True)
    weeks = weeks[averages[:, 0] > 0] / averages[averages[:, 0] > 0]
    if len(weeks) < WEEKDAY_WEEKS // 2 or np.ptp(weeks) == 0:
        return False
    return bool(kruskal(*weeks.T).pvalue < WEEKDAY_P)


def exponential_smoothing(history: np.ndarray, h: int) -> np.ndarray:
    """Holt's method with a damped trend, plus a weekly pattern only when the data shows one."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    history = history[-FIT_DAYS:]
    if len(history) < WEEK * 2 or not history.any():
        return moving_average(history, h) if len(history) else np.zeros(h)
    seasonal = "add" if has_weekday_pattern(history) else None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = ExponentialSmoothing(history, trend="add", damped_trend=True, seasonal=seasonal,
                                     seasonal_periods=WEEK if seasonal else None,
                                     initialization_method="heuristic").fit()
        return np.clip(model.forecast(h), 0, None)


@dataclass(frozen=True)
class Model:
    key: str
    name: str
    kind: str  # baseline or candidate
    predict: object


MODELS = (
    Model("moving_average", "28-day average", "baseline", moving_average),
    Model("seasonal_naive", "Same day last week", "baseline", seasonal_naive),
    Model("exponential_smoothing", "Exponential smoothing", "candidate", exponential_smoothing),
    Model("tsb", "TSB (days with no sales)", "candidate", tsb),
)


# ---------- Backtests ----------

def fold_starts(length: int) -> list[int]:
    """Index of each backtest's first forecast day, oldest first. Each keeps MIN_TRAIN days
    of history before it and a full HORIZON after it."""
    starts = []
    start = length - HORIZON
    while start >= MIN_TRAIN and len(starts) < MAX_FOLDS:
        starts.append(start)
        start -= STEP
    return sorted(starts)


def bucket(day_ahead: np.ndarray) -> np.ndarray:
    """Week of the forecast (0 to 3); days 29-30 join week 3. Ranges widen with distance."""
    return np.minimum(day_ahead // WEEK, 3)


def level(history: np.ndarray) -> float:
    """How big demand was just before a forecast: the last 28 days' average (or, if those
    were all zero, the whole history's). Errors are divided by it so that ranges learnt
    when the business was small still fit now that it has grown."""
    for part in (history[-AVERAGE_DAYS:], history):
        if len(part) and part.mean() > 0:
            return float(part.mean())
    return 1.0


def ranges(errors: np.ndarray) -> np.ndarray:
    """10th and 90th percentile of past errors (actual − forecast, divided by the level)
    for each forecast week. `errors` is folds × HORIZON. Returns 4 × 2."""
    weeks = bucket(np.arange(errors.shape[1]))
    return np.array([np.quantile(errors[:, weeks == w], [LOW, HIGH]) for w in range(4)])


def backtest(series: np.ndarray, model: Model, starts: list[int]) -> dict:
    forecasts = np.array([model.predict(series[:s], HORIZON) for s in starts])
    actuals = np.array([series[s:s + HORIZON] for s in starts])
    errors = actuals - forecasts
    levels = np.array([level(series[:s]) for s in starts])
    scaled = errors / levels[:, None]
    # MASE: error relative to how much the history changes from one week to the next.
    scales = [np.mean(np.abs(series[WEEK:s] - series[:s - WEEK])) for s in starts]
    mase = [np.mean(np.abs(e)) / scale for e, scale in zip(errors, scales) if scale > 0]
    total = actuals.sum()
    # Coverage: each later fold is checked against a range built only from earlier folds.
    held = []
    weeks = bucket(np.arange(HORIZON))
    for k in range(EARLIER_FOLDS, len(starts)):
        band = ranges(scaled[:k])[weeks] * levels[k]
        low = np.maximum(forecasts[k] + band[:, 0], 0)
        high = forecasts[k] + band[:, 1]
        held.extend((actuals[k] >= low) & (actuals[k] <= high))
    # How far off the 30-day total was, as a share of the actual total, averaged over folds.
    fold_totals = actuals.sum(axis=1)
    total_error = [abs(e.sum()) / t for e, t in zip(errors, fold_totals) if t > 0]
    return {
        "scaled": scaled,
        "wape": float(np.abs(errors).sum() / total) if total > 0 else None,
        "total_error": float(np.mean(total_error)) if total_error else None,
        "mase": float(np.mean(mase)) if mase else None,
        "coverage": float(np.mean(held)) if held else None,
    }


def choose(results: dict[str, dict]) -> tuple[str, str]:
    """Pick the model to show and say why in plain words."""
    def wape(key):
        value = results[key]["wape"]
        return float("inf") if value is None else value

    def mase(key):
        value = results[key]["mase"]
        return float("inf") if value is None else value

    baselines = [m.key for m in MODELS if m.kind == "baseline"]
    candidates = [m.key for m in MODELS if m.kind == "candidate"]
    base = min(baselines, key=wape)
    best = min(candidates, key=wape)
    names = {m.key: m.name for m in MODELS}
    if wape(best) <= wape(base) - CLEARLY_BETTER_WAPE and mase(best) < mase(base):
        return best, f"{names[best]} beat the best simple method ({names[base]}) in the backtests."
    return base, (f"No model beat {names[base]} clearly enough in the backtests, "
                  "so this simple method is used.")


def forecast_series(series: pd.Series) -> dict:
    """Backtest every model on one series, choose one, and forecast the next HORIZON days."""
    values = series.to_numpy()
    last_day = series.index[-1].date()
    days = [last_day + timedelta(days=d + 1) for d in range(HORIZON)]
    history = [{"day": d.date().isoformat(), "actual": round(float(v), 2)}
               for d, v in series.iloc[-HISTORY_SHOWN:].items()]
    starts = fold_starts(len(values))
    if len(starts) < MIN_FOLDS:
        point = moving_average(values, HORIZON) if len(values) else np.zeros(HORIZON)
        return {
            "status": "not_tested",
            "why": (f"Only {len(values)} days of history. Testing a forecast needs at least "
                    f"{MIN_TRAIN + HORIZON + STEP * (MIN_FOLDS - 1)} days, so this is the 28-day average, untested."),
            "chosen_model": "moving_average",
            "models": [],
            "folds": len(starts),
            "history": history,
            "forecast": [{"day": d.isoformat(), "forecast": round(float(p), 2), "low": None, "high": None}
                         for d, p in zip(days, point)],
            "next_30_days": {"forecast": round(float(point.sum()), 2), "low": None, "high": None},
        }

    results = {m.key: backtest(values, m, starts) for m in MODELS}
    chosen, why = choose(results)
    model = next(m for m in MODELS if m.key == chosen)
    point = model.predict(values, HORIZON)
    scaled = results[chosen]["scaled"]
    now = level(values)
    band = ranges(scaled)[bucket(np.arange(HORIZON))] * now
    # The range for the 30-day total comes from the folds' 30-day total errors, not from adding up days.
    total_low, total_high = np.quantile(scaled.sum(axis=1), [LOW, HIGH]) * now
    return {
        "status": "tested",
        "why": why,
        "chosen_model": chosen,
        "models": [
            {"key": m.key, "name": m.name, "kind": m.kind,
             "wape": rounded(results[m.key]["wape"], 4), "mase": rounded(results[m.key]["mase"], 3),
             "total_error": rounded(results[m.key]["total_error"], 4),
             "coverage": rounded(results[m.key]["coverage"], 3)}
            for m in MODELS
        ],
        "folds": len(starts),
        "first_test_day": series.index[starts[0]].date().isoformat(),
        "history": history,
        "forecast": [
            {"day": d.isoformat(), "forecast": round(float(p), 2),
             "low": round(float(max(p + lo, 0)), 2), "high": round(float(p + hi), 2)}
            for d, p, (lo, hi) in zip(days, point, band)
        ],
        "next_30_days": {
            "forecast": round(float(point.sum()), 2),
            "low": round(float(max(point.sum() + total_low, 0)), 2),
            "high": round(float(point.sum() + total_high), 2),
        },
    }


def rounded(value, places):
    return None if value is None else round(value, places)


def demand_forecast(demand: pd.DataFrame, first_day: date, last_day: date, measure: str) -> dict:
    """Forecasts of one measure for the whole business and for each category."""
    if measure not in MEASURES:
        raise ValueError(f"Unknown measure: {measure}")
    categories = sorted(demand["category"].unique().tolist())
    total = forecast_series(daily_series(demand, first_day, last_day, measure))
    by_category = [{"category": category,
                    **forecast_series(daily_series(demand, first_day, last_day, measure, category))}
                   for category in categories]
    return {"measure": measure, "horizon_days": HORIZON, "total": total, "categories": by_category}


# Forecasts take a few seconds, so recent results are kept, keyed by the data they came from.
CACHE_SIZE = 16
_CACHE: OrderedDict = OrderedDict()


def cached(key: tuple, compute):
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    value = compute()
    _CACHE[key] = value
    if len(_CACHE) > CACHE_SIZE:
        _CACHE.popitem(last=False)
    return value


def data_key(frame: pd.DataFrame) -> int:
    """Changes whenever any row changes, whatever the row order, so an import never shows a stale forecast."""
    return int(pd.util.hash_pandas_object(frame.sort_values(list(frame.columns)), index=False).sum())
