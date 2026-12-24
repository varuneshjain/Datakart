"""Churn model: which customers are likely to place no order in the next 90 days.

Following section 9.2 of the plan:
- Trained on the training snapshots, tested on the test snapshot (app/ml/snapshots.py).
- Logistic regression against random forest, both compared with a simple rule
  ("the longer since the last order, the likelier to churn").
- Metrics: PR-AUC, ROC-AUC, Brier score and top-decile lift.
- Logistic regression is kept unless random forest is clearly better.
- Display gate: if the model does not beat the simple rule, or the test snapshot has
  fewer than 100 customers in either class, the page shows the rule's risk level,
  labelled as such, and no model numbers.

Each customer gets up to three reasons, in plain words: the features that raise
their risk the most (what happens to the risk if that feature were typical).
"""

from collections import OrderedDict
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from app.ml.snapshots import FEATURES

MIN_PER_CLASS = 100
# Random forest replaces logistic regression only if it is clearly better.
CLEARLY_BETTER_PR_AUC = 0.02
# The model must beat the simple rule by at least this much PR-AUC to be shown.
BEATS_RULE_PR_AUC = 0.01
# Simple rule: days since the last order, in these bands, each with its churn rate in training.
RULE_BANDS = [30, 60, 90, 180, 365]
# Risk levels from the churn probability.
HIGH, MEDIUM = 0.7, 0.4
# Simple-rule risk levels from days since the last order, when the model is not shown.
RULE_HIGH_DAYS, RULE_MEDIUM_DAYS = 120, 60
REASONS = 3

# The model uses a few features that do not repeat each other. With all of them (orders_365
# equals orders_ever in a young business, spend ≈ orders × average order), the weights cancel
# out and the reasons stop making sense, for no gain in accuracy.
MODEL_FEATURES = ["recency_days", "tenure_days", "orders_90", "orders_365", "average_order_value_365",
                  "return_rate_365"]
RATES = ["return_rate_365"]
COUNTS = [f for f in MODEL_FEATURES if f not in RATES]
assert set(MODEL_FEATURES) <= set(FEATURES)


def design(model):
    """Counts and money are log-scaled, then standardised; the marketplace is one-hot."""
    columns = ColumnTransformer([
        ("counts", make_pipeline(FunctionTransformer(np.log1p, feature_names_out="one-to-one"), StandardScaler()),
         COUNTS),
        ("rates", StandardScaler(), RATES),
        ("marketplace", OneHotEncoder(handle_unknown="ignore"), ["marketplace_id"]),
    ])
    return Pipeline([("columns", columns), ("model", model)])


def models() -> dict:
    return {
        "logistic_regression": design(LogisticRegression(max_iter=2000)),
        "random_forest": design(RandomForestClassifier(n_estimators=300, min_samples_leaf=20,
                                                       random_state=0, n_jobs=1)),
    }


@dataclass
class SimpleRule:
    """Churn rate of training customers in each band of days since the last order."""
    rates: dict

    @classmethod
    def fit(cls, train: pd.DataFrame) -> "SimpleRule":
        band = band_of(train["recency_days"])
        overall = float(train["churned"].mean())
        rates = {b: float(train.loc[band == b, "churned"].mean()) if (band == b).any() else overall
                 for b in range(len(RULE_BANDS) + 1)}
        return cls(rates)

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        return band_of(rows["recency_days"]).map(self.rates).to_numpy(dtype=float)


def band_of(recency: pd.Series) -> pd.Series:
    return pd.Series(np.searchsorted(RULE_BANDS, recency.to_numpy(), side="left"), index=recency.index)


def top_decile_lift(labels: np.ndarray, scores: np.ndarray) -> float:
    """Churn rate among the 10% highest scores ÷ the overall churn rate."""
    n = max(1, int(round(len(scores) * 0.1)))
    top = np.argsort(-scores, kind="stable")[:n]
    overall = labels.mean()
    return float(labels[top].mean() / overall) if overall > 0 else float("nan")


def metrics(labels: np.ndarray, scores: np.ndarray) -> dict:
    return {
        "pr_auc": round(float(average_precision_score(labels, scores)), 3),
        "roc_auc": round(float(roc_auc_score(labels, scores)), 3),
        "brier": round(float(brier_score_loss(labels, scores)), 3),
        "top_decile_lift": round(top_decile_lift(labels, scores), 2),
    }


def calibration(labels: np.ndarray, scores: np.ndarray, bins: int = 10) -> list[dict]:
    """Average predicted risk against the actual churn rate, in ten equal groups by risk."""
    order = np.argsort(scores, kind="stable")
    rows = []
    for part in np.array_split(order, bins):
        if len(part):
            rows.append({"customers": int(len(part)), "predicted": round(float(scores[part].mean()), 3),
                         "actual": round(float(labels[part].mean()), 3)})
    return rows


def choose(results: dict, rule: dict, test_counts: dict) -> tuple[str, bool, str]:
    """Which model to keep, whether to show it, and why, in plain words."""
    lr, rf = results["logistic_regression"], results["random_forest"]
    chosen = "logistic_regression"
    if rf["pr_auc"] >= lr["pr_auc"] + CLEARLY_BETTER_PR_AUC and rf["brier"] <= lr["brier"]:
        chosen = "random_forest"
    best = results[chosen]
    small = [name for name, n in test_counts.items() if n < MIN_PER_CLASS]
    if small:
        return chosen, False, (f"The test snapshot has fewer than {MIN_PER_CLASS} customers who "
                               f"{' and '.join(small)}, so the model cannot be judged fairly.")
    if best["pr_auc"] < rule["pr_auc"] + BEATS_RULE_PR_AUC or best["roc_auc"] <= rule["roc_auc"]:
        return chosen, False, "The model does not beat the simple rule (days since the last order)."
    return chosen, True, "The model beats the simple rule on the test snapshot."


def describe(feature: str, row: pd.Series) -> str:
    """One reason in plain words, from the customer's own value."""
    value = row[feature]
    periods = {"orders_30": "30 days", "orders_90": "90 days", "orders_365": "year"}
    if feature in periods and value == 0:
        return f"No orders in the last {periods[feature]}"
    if feature == "average_order_value_365" and row.get("orders_365", 1) == 0:
        return "No orders in the last year"
    words = {
        "recency_days": f"No order for {int(value)} days",
        "tenure_days": f"First order {int(value)} days ago",
        "orders_30": f"{int(value)} orders in the last 30 days",
        "orders_90": f"{int(value)} orders in the last 90 days",
        "orders_365": f"{int(value)} orders in the last year",
        "orders_ever": f"{int(value)} orders in total",
        "spend_90": f"Spent ₹{value:,.0f} in the last 90 days",
        "spend_365": f"Spent ₹{value:,.0f} in the last year",
        "average_order_value_365": f"Average order ₹{value:,.0f}",
        "average_days_between_orders": f"Orders about every {int(round(value))} days",
        "delivered_units_365": f"{int(value)} units delivered in the last year",
        "returned_units_365": f"Returned {int(value)} units in the last year",
        "return_rate_365": f"Returned {value:.0%} of delivered units",
    }
    return words[feature]


def log_odds(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def reasons(model, rows: pd.DataFrame, typical: pd.Series, probabilities: np.ndarray,
            levels: list[str]) -> list[list[str]]:
    """For each customer at medium or high risk, the features that raise the risk the most.

    A feature's contribution is how much the risk (in log-odds, so very high risks still
    differ) would fall if that one feature had the typical training value.
    """
    base = log_odds(probabilities)
    drops = []
    for feature in MODEL_FEATURES:
        changed = rows.copy()
        changed[feature] = typical[feature]
        drops.append(base - log_odds(model.predict_proba(changed)[:, 1]))
    drops = np.vstack(drops).T  # customers × features
    result = []
    for i in range(len(rows)):
        if levels[i] == "Low":
            result.append([])
            continue
        order = np.argsort(-drops[i], kind="stable")
        result.append([describe(MODEL_FEATURES[j], rows.iloc[i]) for j in order[:REASONS] if drops[i, j] > 0.05])
    return result


def rule_level(recency: int) -> str:
    if recency > RULE_HIGH_DAYS:
        return "High"
    return "Medium" if recency > RULE_MEDIUM_DAYS else "Low"


def risk_level(probability: float) -> str:
    if probability >= HIGH:
        return "High"
    return "Medium" if probability >= MEDIUM else "Low"


def train_and_score(snapshots: dict) -> dict | None:
    """Train, test, choose, apply the display gate, and score every customer on the last day."""
    train, test, now = snapshots["train"], snapshots["test"], snapshots["now"]
    if train is None or test is None or train["churned"].nunique() < 2 or test["churned"].nunique() < 2:
        return None
    columns = ["marketplace_id", *MODEL_FEATURES]
    x_train, y_train = train[columns], train["churned"].astype(int).to_numpy()
    x_test, y_test = test[columns], test["churned"].astype(int).to_numpy()

    rule = SimpleRule.fit(train)
    rule_metrics = metrics(y_test, rule.predict(test))
    fitted, results = {}, {}
    for name, model in models().items():
        model.fit(x_train, y_train)
        fitted[name] = model
        results[name] = metrics(y_test, model.predict_proba(x_test)[:, 1])
    test_counts = {"churned": int(y_test.sum()), "stayed": int((y_test == 0).sum())}
    chosen, shown, why = choose(results, rule_metrics, test_counts)
    model = fitted[chosen]

    x_now = now[columns]
    if shown:
        probabilities = model.predict_proba(x_now)[:, 1]
        typical = train[MODEL_FEATURES].median()
        levels = [risk_level(p) for p in probabilities]
        why_lists = reasons(model, x_now, typical, probabilities, levels)
    else:
        probabilities = np.full(len(now), np.nan)
        why_lists = [[describe("recency_days", row)] for _, row in now.iterrows()]
        levels = [rule_level(int(r)) for r in now["recency_days"]]

    scored = now[["customer_id", "marketplace_id", "recency_days", "orders_365", "spend_365"]].copy()
    scored["probability"] = probabilities
    scored["level"] = levels
    scored["reasons"] = why_lists
    return {
        "plan": {"train": [d.isoformat() for d in snapshots["plan"]["train"]],
                 "test": snapshots["plan"]["test"].isoformat()},
        "train_rows": int(len(train)),
        "test_counts": test_counts,
        "metrics": {"simple_rule": rule_metrics, **results},
        "chosen_model": chosen,
        "features": MODEL_FEATURES,
        "shown": shown,
        "why": why,
        "calibration": calibration(y_test, model.predict_proba(x_test)[:, 1]),
        "scored": scored,
    }


# A small in-memory cache, so the page does not retrain on every visit.
# The key changes whenever the business's orders or returns change.
_CACHE: OrderedDict = OrderedDict()
CACHE_SIZE = 8


def cached(key: tuple, compute):
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    value = compute()
    _CACHE[key] = value
    if len(_CACHE) > CACHE_SIZE:
        _CACHE.popitem(last=False)
    return value
