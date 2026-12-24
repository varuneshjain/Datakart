"""Weekly demand forecasts per product (style), tested with rolling backtests.

Weeks are 7-day blocks that end on the last day with data, so the latest week is complete.
A product gets a forecast only if it sold at least 1 unit a week on average over the last
26 weeks and has 26 weeks of history; others are labelled "insufficient data" and show their
average rate only (docs/IMPLEMENTATION_PLAN.md, section 9.3).

Stockouts: a week in which the product's sizes and colours were in stock on fewer than half
of the days says little about demand. Such weeks are not scored in backtests, and in the
history a model sees they are replaced by the average of the weeks before them.

One model is chosen for all products together, by backtest errors pooled across products,
because one product's few weekly sales are too noisy to choose a model on their own.
"""

import warnings
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import text

from app.ml.forecast import CLEARLY_BETTER_WAPE, LOW, HIGH, cached, tsb  # noqa: F401  (cached is re-exported)

WEEKS_AHEAD = 4
STEP_WEEKS = 2
MAX_FOLDS = 12
MIN_FOLDS = 6
MIN_HISTORY_WEEKS = 26      # before the earliest backtest start, and to qualify for a forecast
MIN_UNITS_PER_WEEK = 1.0    # average over the last 26 weeks, to qualify for a forecast
IN_STOCK_SHARE = 0.5        # below this share of in-stock variant-days, a week is a stockout week
AVERAGE_WEEKS = 8
EARLIER_FOLDS = 4
HISTORY_SHOWN = 26

UNITS = """
select p.style_code, (o.ordered_at at time zone 'Asia/Kolkata')::date as day, sum(i.quantity) as units
from app.orders o
join app.order_items i on i.organization_id = o.organization_id and i.order_id = o.id
join app.product_variants v on v.organization_id = i.organization_id and v.id = i.variant_id
join app.products p on p.organization_id = v.organization_id and p.id = v.product_id
where o.organization_id = :org and o.order_type = 'consumer' and i.status <> 'cancelled'
group by 1, 2
"""

# Share of a product's sizes and colours that had stock at the end of each day.
STOCK = """
with variant_days as (
    select x.variant_id, x.snapshot_date, sum(x.on_hand) > 0 as in_stock
    from app.inventory_snapshots x
    where x.organization_id = :org
    group by 1, 2
)
select p.style_code, d.snapshot_date as day, avg(d.in_stock::int) as in_stock_share
from variant_days d
join app.product_variants v on v.organization_id = :org and v.id = d.variant_id
join app.products p on p.organization_id = v.organization_id and p.id = v.product_id
group by 1, 2
"""

PRODUCTS = """
select p.style_code, p.name, c.name as category
from app.products p
join app.categories c on c.organization_id = p.organization_id and c.id = p.category_id
where p.organization_id = :org
"""


def load(session, organization_id) -> dict:
    params = {"org": organization_id}
    units = pd.DataFrame(session.execute(text(UNITS), params).mappings().all(),
                         columns=["style_code", "day", "units"])
    stock = pd.DataFrame(session.execute(text(STOCK), params).mappings().all(),
                         columns=["style_code", "day", "in_stock_share"])
    products = pd.DataFrame(session.execute(text(PRODUCTS), params).mappings().all(),
                            columns=["style_code", "name", "category"])
    for frame in (units, stock):
        frame["day"] = pd.to_datetime(frame["day"]).astype("datetime64[us]")
    units["units"] = units["units"].astype(float)
    stock["in_stock_share"] = stock["in_stock_share"].astype(float)
    return {"units": units, "stock": stock, "products": products}


@dataclass
class Weekly:
    """Every product's weekly demand on one shared calendar of weeks (oldest first)."""
    week_ends: list[date]
    styles: list[str]
    units: np.ndarray     # products × weeks; NaN before the product's first sale
    stockout: np.ndarray  # products × weeks; True for stockout weeks
    stock_known: bool
    full: dict = None     # product -> filled history from its first sale (set by run)
    offsets: dict = None  # product -> week of its first sale


def weekly(data: dict, first_day: date, last_day: date) -> Weekly:
    weeks = ((last_day - first_day).days + 1) // 7
    starts = pd.Timestamp(last_day - timedelta(days=7 * weeks - 1))
    week_ends = [last_day - timedelta(days=7 * (weeks - 1 - k)) for k in range(weeks)]

    def week_of(days: pd.Series) -> pd.Series:
        return (days - starts).dt.days // 7

    units = data["units"][data["units"]["day"] >= starts]
    styles = sorted(set(data["products"]["style_code"]) | set(units["style_code"]))
    index = {s: i for i, s in enumerate(styles)}
    grid = np.zeros((len(styles), weeks))
    table = units.assign(week=week_of(units["day"])).groupby(["style_code", "week"])["units"].sum()
    for (style, week), value in table.items():
        grid[index[style], week] = value
    # A product's history starts at its first sale.
    first = data["units"].groupby("style_code")["day"].min()
    for style, day in first.items():
        week = (day - starts).days // 7
        if week > 0:
            grid[index[style], :week] = np.nan
    for style in styles:
        if style not in first.index:
            grid[index[style], :] = np.nan

    stockout = np.zeros_like(grid, dtype=bool)
    stock = data["stock"][(data["stock"]["day"] >= starts) & (data["stock"]["day"] <= pd.Timestamp(last_day))]
    if not stock.empty:
        share = stock.assign(week=week_of(stock["day"])).groupby(["style_code", "week"])["in_stock_share"].mean()
        for (style, week), value in share.items():
            if style in index and value < IN_STOCK_SHARE:
                stockout[index[style], week] = True
    return Weekly(week_ends, styles, grid, stockout, not stock.empty)


def filled(history: np.ndarray, stockout: np.ndarray) -> np.ndarray:
    """History a model may learn from: weeks before the first sale removed, and stockout
    weeks replaced by the average of the (filled) weeks before them."""
    keep = ~np.isnan(history)
    values = history[keep].copy()
    out = stockout[keep]
    for k in np.flatnonzero(out):
        earlier = values[max(0, k - AVERAGE_WEEKS):k]
        values[k] = earlier.mean() if len(earlier) else 0.0
    return values


# ---------- Models on one product's filled weekly history ----------

def moving_average(history: np.ndarray, h: int) -> np.ndarray:
    return np.full(h, history[-AVERAGE_WEEKS:].mean() if len(history) else 0.0)


def last_week(history: np.ndarray, h: int) -> np.ndarray:
    return np.full(h, history[-1] if len(history) else 0.0)


def exponential_smoothing(history: np.ndarray, h: int) -> np.ndarray:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    if len(history) < 8 or not history.any():
        return moving_average(history, h)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(history, trend="add", damped_trend=True,
                                   initialization_method="heuristic").fit(use_brute=False)
        return np.clip(fit.forecast(h), 0, None)


def level(history: np.ndarray) -> float:
    """Recent weekly demand, used to scale errors and the boosted model's inputs."""
    for part in (history[-AVERAGE_WEEKS:], history):
        if len(part) and part.mean() > 0:
            return float(part.mean())
    return 1.0


FEATURE_WEEKS = 26


def anchor_features(history: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Inputs for the boosted model at every week t from AVERAGE_WEEKS to the end, using only
    weeks before t, divided by the recent level so products of any size compare.
    Returns the level and the inputs, one row per t (row 0 is t = AVERAGE_WEEKS)."""
    n = len(history)
    sums = np.concatenate([[0.0], np.cumsum(history)])
    sold = np.concatenate([[0], np.cumsum(history > 0)])
    t = np.arange(AVERAGE_WEEKS, n + 1)
    recent = (sums[t] - sums[t - AVERAGE_WEEKS]) / AVERAGE_WEEKS
    overall = sums[t] / t
    scale = np.where(recent > 0, recent, np.where(overall > 0, overall, 1.0))  # same as level()
    since = np.maximum(0, t - FEATURE_WEEKS)
    long_average = (sums[t] - sums[since]) / (t - since)
    last = np.stack([history[t - 4 + j] for j in range(4)], axis=1)
    inputs = np.column_stack([last / scale[:, None], long_average / scale,
                              (sold[t] - sold[t - AVERAGE_WEEKS]) / AVERAGE_WEEKS, np.minimum(t, 104) / 52])
    return scale, inputs


class Boosted:
    """One gradient-boosting model across all products: learns how a week relates to the
    weeks before it, in relative terms, from every product's history.

    Inputs for a week depend only on earlier weeks, so they are built once for the whole
    history; each backtest then trains only on rows whose target week is before its start."""

    def __init__(self, histories: dict[int, np.ndarray], offsets: dict[int, int]):
        self.offsets = offsets
        self.inputs, rows, targets, target_weeks = {}, [], [], []
        for i, history in histories.items():
            if len(history) < AVERAGE_WEEKS + 1:
                continue
            scale, inputs = anchor_features(history)
            self.inputs[i] = (scale, inputs)
            t = np.arange(AVERAGE_WEEKS, len(history) + 1)
            for ahead in range(1, WEEKS_AHEAD + 1):
                ok = t + ahead - 1 < len(history)
                rows.append(np.column_stack([inputs[ok], np.full(ok.sum(), ahead)]))
                targets.append(history[t[ok] + ahead - 1] / scale[ok])
                target_weeks.append(offsets[i] + t[ok] + ahead - 1)
        self.rows = np.concatenate(rows) if rows else np.zeros((0, 8))
        self.targets = np.concatenate(targets) if targets else np.zeros(0)
        self.target_weeks = np.concatenate(target_weeks) if target_weeks else np.zeros(0)

    def fit(self, start: int) -> "Boosted":
        """Train on weeks before `start` only."""
        from sklearn.ensemble import HistGradientBoostingRegressor

        use = self.target_weeks < start
        self.model = None
        if use.sum() >= 200:
            self.model = HistGradientBoostingRegressor(
                max_iter=100, learning_rate=0.08, min_samples_leaf=40, random_state=0,
            ).fit(self.rows[use], self.targets[use])
        return self

    def predict(self, i: int, start: int, history: np.ndarray) -> np.ndarray:
        t = start - self.offsets[i]
        if self.model is None or i not in self.inputs or t < AVERAGE_WEEKS:
            return moving_average(history, WEEKS_AHEAD)
        scale, inputs = self.inputs[i]
        row = inputs[t - AVERAGE_WEEKS]
        rows = np.array([[*row, ahead] for ahead in range(1, WEEKS_AHEAD + 1)])
        return np.clip(self.model.predict(rows) * scale[t - AVERAGE_WEEKS], 0, None)


@dataclass(frozen=True)
class Model:
    key: str
    name: str
    kind: str
    local: object = None  # function(history, h); None for the boosted model


MODELS = (
    Model("moving_average", "8-week average", "baseline", moving_average),
    Model("last_week", "Last week", "baseline", last_week),
    Model("exponential_smoothing", "Exponential smoothing", "candidate", exponential_smoothing),
    Model("tsb", "TSB (weeks with no sales)", "candidate", tsb),
    Model("boosted", "Gradient boosting across products", "candidate", None),
)


def average_rate(units: np.ndarray, stockout: np.ndarray, end: int) -> tuple[float, int]:
    """Average weekly units over the last 26 weeks before `end` (exclusive), counting only
    weeks that were not stockouts, and how many weeks of history there are."""
    history, out = units[:end], stockout[:end]
    known = ~np.isnan(history)
    recent = history[known][-MIN_HISTORY_WEEKS:]
    in_stock = recent[~out[known][-MIN_HISTORY_WEEKS:]]
    return (float(in_stock.mean()) if len(in_stock) else 0.0), int(known.sum())


def qualifies(units: np.ndarray, stockout: np.ndarray, end: int) -> bool:
    """Enough history and enough sales before week `end` (exclusive)."""
    average, weeks = average_rate(units, stockout, end)
    return weeks >= MIN_HISTORY_WEEKS and average >= MIN_UNITS_PER_WEEK


def fold_starts(weeks: int) -> list[int]:
    starts, start = [], weeks - WEEKS_AHEAD
    while start >= MIN_HISTORY_WEEKS and len(starts) < MAX_FOLDS:
        starts.append(start)
        start -= STEP_WEEKS
    return sorted(starts)


def predictions(data: Weekly, boosted: Boosted, start: int, rows: list[int]) -> dict[str, np.ndarray]:
    """Every model's forecast of the WEEKS_AHEAD weeks from `start`, for the given products,
    using only weeks before `start`. Filling stockout weeks looks only backwards, so a product's
    history before `start` is the start of its whole filled history."""
    boosted.fit(start)
    histories = {i: data.full[i][:start - data.offsets[i]] for i in rows}
    out = {}
    for model in MODELS:
        if model.local is None:
            out[model.key] = np.array([boosted.predict(i, start, histories[i]) for i in rows])
        else:
            out[model.key] = np.array([model.local(histories[i], WEEKS_AHEAD) for i in rows])
    return out


def run(data: Weekly) -> dict:
    weeks = len(data.week_ends)
    starts = fold_starts(weeks)
    data.full = {i: filled(data.units[i], data.stockout[i]) for i in range(len(data.styles))}
    data.offsets = {i: int(np.argmax(~np.isnan(data.units[i]))) if (~np.isnan(data.units[i])).any() else weeks
                    for i in range(len(data.styles))}
    boosted = Boosted(data.full, data.offsets)
    eligible = [i for i in range(len(data.styles)) if qualifies(data.units[i], data.stockout[i], weeks)]
    names = {m.key: m.name for m in MODELS}

    # Backtests: products that qualified on each start day, scored on weeks that were not stockouts.
    errors = {m.key: [] for m in MODELS}      # per fold: products × weeks, scaled, NaN where not scored
    raw = {m.key: [0.0, 0.0] for m in MODELS}  # absolute error, actual
    mase = {m.key: [] for m in MODELS}
    totals = {m.key: [] for m in MODELS}
    for s in starts:
        rows = [i for i in range(len(data.styles)) if qualifies(data.units[i], data.stockout[i], s)]
        if not rows:
            continue
        forecasts = predictions(data, boosted, s, rows)
        actual = data.units[rows, s:s + WEEKS_AHEAD]
        scored = ~data.stockout[rows, s:s + WEEKS_AHEAD] & ~np.isnan(actual)
        before = [data.full[i][:s - data.offsets[i]] for i in rows]
        levels = np.array([level(history) for history in before])
        scales = [np.mean(np.abs(np.diff(history))) if len(history) > 1 else 0.0 for history in before]
        for key, forecast in forecasts.items():
            error = np.where(scored, actual - forecast, np.nan)
            errors[key].append(error / levels[:, None])
            raw[key][0] += np.nansum(np.abs(error))
            raw[key][1] += np.nansum(np.where(scored, actual, 0))
            for e, scale in zip(error, scales):
                if scale > 0 and not np.isnan(e).all():
                    mase[key].append(np.nanmean(np.abs(e)) / scale)
            for e, a, ok in zip(error, actual, scored):
                if ok.all() and a.sum() > 0:
                    totals[key].append(abs(e.sum()) / a.sum())

    if len(starts) < MIN_FOLDS or not eligible:
        tested, chosen, why, metrics, band, total_band = False, "moving_average", (
            f"Not enough history to test forecasts: backtests need {MIN_HISTORY_WEEKS + WEEKS_AHEAD + STEP_WEEKS * (MIN_FOLDS - 1)} "
            "weeks of data. Forecasts use the 8-week average, untested."), [], None, None
    else:
        tested = True
        summary = {}
        for model in MODELS:
            absolute, actual = raw[model.key]
            summary[model.key] = {
                "wape": float(absolute / actual) if actual > 0 else None,
                "mase": float(np.mean(mase[model.key])) if mase[model.key] else None,
                "total_error": float(np.mean(totals[model.key])) if totals[model.key] else None,
                "coverage": coverage(errors[model.key]),
            }
        chosen, why = choose(summary, names)
        pooled = np.concatenate(errors[chosen])
        band = np.array([np.nanquantile(pooled[:, w], [LOW, HIGH]) for w in range(WEEKS_AHEAD)])
        complete = pooled[~np.isnan(pooled).any(axis=1)]
        total_band = np.quantile(complete.sum(axis=1), [LOW, HIGH]) if len(complete) else None
        metrics = [{"key": m.key, "name": m.name, "kind": m.kind,
                    **{k: (None if v is None else round(v, 4)) for k, v in summary[m.key].items()}}
                   for m in MODELS]

    final = predictions(data, boosted, weeks, eligible)[chosen] if eligible else np.zeros((0, WEEKS_AHEAD))
    return {"tested": tested, "chosen_model": chosen, "why": why, "models": metrics, "folds": len(starts),
            "eligible": eligible, "final": final, "band": band, "total_band": total_band}


def coverage(fold_errors: list[np.ndarray]) -> float | None:
    """Share of scored weeks whose actual value fell in an 80% range built only from earlier folds."""
    held = []
    for k in range(EARLIER_FOLDS, len(fold_errors)):
        earlier = np.concatenate(fold_errors[:k])
        for w in range(WEEKS_AHEAD):
            low, high = np.nanquantile(earlier[:, w], [LOW, HIGH])
            current = fold_errors[k][:, w]
            current = current[~np.isnan(current)]
            held.extend((current >= low) & (current <= high))
    return float(np.mean(held)) if held else None


def choose(summary: dict, names: dict) -> tuple[str, str]:
    def score(key, metric):
        value = summary[key][metric]
        return float("inf") if value is None else value

    base = min((m.key for m in MODELS if m.kind == "baseline"), key=lambda k: score(k, "wape"))
    best = min((m.key for m in MODELS if m.kind == "candidate"), key=lambda k: score(k, "wape"))
    if score(best, "wape") <= score(base, "wape") - CLEARLY_BETTER_WAPE and score(best, "mase") < score(base, "mase"):
        return best, f"{names[best]} beat the best simple method ({names[base]}) in the backtests, pooled across products."
    return base, (f"No model beat {names[base]} clearly enough in the backtests, so this simple method is used "
                  "for every product.")


def product_forecast(data: dict, first_day: date, last_day: date) -> dict:
    """Weekly forecasts for the next 4 weeks for every product that sells enough."""
    grid = weekly(data, first_day, last_day)
    result = run(grid)
    info = data["products"].set_index("style_code")
    weeks = len(grid.week_ends)
    future = [last_day + timedelta(days=7 * (k + 1)) for k in range(WEEKS_AHEAD)]
    forecast_of = {grid.styles[i]: row for i, row in zip(result["eligible"], result["final"])}

    products = []
    for i, style in enumerate(grid.styles):
        units = grid.units[i]
        average, history_weeks = average_rate(units, grid.stockout[i], weeks)
        history = [{"week_end": grid.week_ends[k].isoformat(),
                    "units": None if np.isnan(units[k]) else float(units[k]),
                    "stockout": bool(grid.stockout[i, k])}
                   for k in range(max(0, weeks - HISTORY_SHOWN), weeks)]
        row = {
            "style_code": style,
            "product_name": info["name"].get(style, style),
            "category": info["category"].get(style),
            "weeks_of_history": history_weeks,
            "average_per_week": round(average, 2),
            "stockout_weeks": int(grid.stockout[i][-MIN_HISTORY_WEEKS:].sum()),
            "history": history,
        }
        if style in forecast_of:
            point = forecast_of[style]
            scale = level(grid.full[i])
            band = result["band"]
            row["status"] = "forecast" if result["tested"] else "untested"
            row["forecast"] = [
                {"week_end": d.isoformat(), "forecast": round(float(p), 2),
                 "low": None if band is None else round(float(max(p + band[w, 0] * scale, 0)), 2),
                 "high": None if band is None else round(float(p + band[w, 1] * scale), 2)}
                for w, (d, p) in enumerate(zip(future, point))]
            total = float(point.sum())
            tb = result["total_band"]
            row["next_4_weeks"] = {"forecast": round(total, 2),
                                   "low": None if tb is None else round(float(max(total + tb[0] * scale, 0)), 2),
                                   "high": None if tb is None else round(float(total + tb[1] * scale), 2)}
        else:
            row["status"] = "insufficient_data"
            row["forecast"] = []
            row["next_4_weeks"] = None
        products.append(row)

    products.sort(key=lambda p: (p["status"] == "insufficient_data",
                                 -(p["next_4_weeks"] or {}).get("forecast", p["average_per_week"] * WEEKS_AHEAD)))
    return {
        "weeks_ahead": WEEKS_AHEAD,
        "last_week_end": grid.week_ends[-1].isoformat(),
        "stock_history_available": grid.stock_known,
        "rules": {"min_units_per_week": MIN_UNITS_PER_WEEK, "min_history_weeks": MIN_HISTORY_WEEKS,
                  "in_stock_share": IN_STOCK_SHARE},
        "model": {key: result[key] for key in ("tested", "chosen_model", "why", "models", "folds")},
        "counts": {status: sum(p["status"] == status for p in products)
                   for status in ("forecast", "untested", "insufficient_data")},
        "products": products,
    }
