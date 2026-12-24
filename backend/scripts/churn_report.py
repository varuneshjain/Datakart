"""Train the churn model for one business and print its evaluation report.

    .venv\\Scripts\\python.exe -m scripts.churn_report "Business name"
    .venv\\Scripts\\python.exe -m scripts.churn_report "Business name" --save

Uses the same snapshots and model code as the Customers page. With --save, the report
is also written to docs/CHURN_EVALUATION.md. Nothing is saved in the database.
"""

import argparse
from datetime import date
from pathlib import Path

from sqlalchemy import text

from app.ml.churn import (
    BEATS_RULE_PR_AUC, CLEARLY_BETTER_PR_AUC, HIGH, MEDIUM, MIN_PER_CLASS, MODEL_FEATURES, train_and_score)
from app.ml.snapshots import CHURN_DAYS, build, leaks, load_activity
from scripts.admin_database import APP_ROLE, get_admin_engine

REPORT = Path(__file__).resolve().parents[2] / "docs" / "CHURN_EVALUATION.md"
NAMES = {"simple_rule": "Simple rule (days since last order)", "logistic_regression": "Logistic regression",
         "random_forest": "Random forest"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("business", help="Name of the business")
    parser.add_argument("--save", action="store_true", help="Also write docs/CHURN_EVALUATION.md")
    args = parser.parse_args()

    with get_admin_engine().connect() as connection:
        transaction = connection.begin()
        try:
            found = connection.execute(text("select id from app.organizations where name = :name"),
                                       {"name": args.business}).scalars().all()
            if len(found) != 1:
                raise SystemExit(f"Found {len(found)} businesses named {args.business!r}. Expected exactly 1.")
            org = found[0]
            owner = connection.execute(text("select user_id from app.organization_members "
                                            "where organization_id = :org and role = 'owner' limit 1"),
                                       {"org": org}).scalar_one()
            is_demo = connection.execute(text("select exists (select 1 from app.orders where organization_id = :org "
                                              "and data_source = 'synthetic')"), {"org": org}).scalar_one()
            last_day = connection.execute(text("select max((ordered_at at time zone 'Asia/Kolkata')::date) "
                                               "from app.orders where organization_id = :org"),
                                          {"org": org}).scalar_one()
            connection.execute(text(f"set local role {APP_ROLE}"))
            connection.execute(text("select set_config('app.user_id', :id, true)"), {"id": str(owner)})
            items, returns = load_activity(connection, org)
        finally:
            transaction.rollback()

    if items.empty:
        raise SystemExit("This business has no customer orders yet.")
    first_day = items["order_day"].min().date()
    snapshots = build(items, returns, first_day, last_day)
    plan = snapshots["plan"]
    if not plan["test"]:
        raise SystemExit("Not enough history: at least 6 months plus 90 days of customer orders are needed.")
    problems = [p for d in [*plan["train"], plan["test"], last_day] for p in leaks(items, returns, d)]
    if problems:
        raise SystemExit("Leakage found, so no model is trained:\n  " + "\n  ".join(problems))
    result = train_and_score(snapshots)
    if result is None:
        raise SystemExit("The snapshots do not have both churned and returning customers, so no model is trained.")

    m = result["metrics"]
    base = result["test_counts"]["churned"] / (result["test_counts"]["churned"] + result["test_counts"]["stayed"])
    lines = [
        "# Churn model evaluation",
        "",
        f"Made on {date.today():%d/%m/%Y} by `scripts/churn_report.py`."
        + (" **SYNTHETIC DEMO DATA**: these results describe made-up customers, not a real business." if is_demo else ""),
        "",
        f"**Churn:** a customer with at least one earlier order who places no order in the next {CHURN_DAYS} days.",
        "",
        "## Data",
        "",
        f"- Customer orders from {first_day:%d/%m/%Y} to {last_day:%d/%m/%Y}.",
        f"- Training: {len(plan['train'])} monthly snapshots, {plan['train'][0]:%d/%m/%Y} to "
        f"{plan['train'][-1]:%d/%m/%Y} ({result['train_rows']:,} customer rows).",
        f"- Test: the snapshot of {plan['test']:%d/%m/%Y}: {result['test_counts']['churned']:,} churned and "
        f"{result['test_counts']['stayed']:,} stayed. No training outcome reaches the test day.",
        "- Leakage test passed: every snapshot is the same when all later data is deleted.",
        f"- Model features: {', '.join(MODEL_FEATURES)}, and the marketplace.",
        "",
        "## Results on the test snapshot",
        "",
        "| Model | PR-AUC | ROC-AUC | Brier score | Top-decile lift |",
        "|---|---|---|---|---|",
        *[f"| {NAMES[name]} | {v['pr_auc']:.3f} | {v['roc_auc']:.3f} | {v['brier']:.3f} | {v['top_decile_lift']:.2f} |"
          for name, v in m.items()],
        "",
        "Higher is better for PR-AUC, ROC-AUC and lift; lower is better for the Brier score. "
        f"With {base:.0%} of test customers churning, the highest possible top-decile lift is {1 / base:.2f}.",
        "",
        "## Decision",
        "",
        f"- **Kept: {NAMES[result['chosen_model']].lower()}.** Random forest replaces logistic regression only if its "
        f"PR-AUC is at least {CLEARLY_BETTER_PR_AUC} higher and its Brier score is not worse.",
        f"- **Display gate: {'open' if result['shown'] else 'closed'}.** {result['why']} The model must beat the "
        f"simple rule's PR-AUC by {BEATS_RULE_PR_AUC} and its ROC-AUC, with at least {MIN_PER_CLASS} customers in "
        "each class of the test snapshot." + ("" if result["shown"] else
                                              " The page shows the simple rule's risk level instead, labelled as such."),
        f"- Risk levels on the page: high from {HIGH:.0%}, medium from {MEDIUM:.0%}.",
        "",
        "## Calibration of the kept model",
        "",
        "Test customers in ten equal groups by predicted risk.",
        "",
        "| Group | Customers | Average predicted risk | Actual churn rate |",
        "|---|---|---|---|",
        *[f"| {i} | {row['customers']} | {row['predicted']:.0%} | {row['actual']:.0%} |"
          for i, row in enumerate(result["calibration"], start=1)],
        "",
    ]
    report = "\n".join(lines)
    print(report)
    if args.save:
        REPORT.write_text(report, encoding="utf-8")
        print(f"Saved to {REPORT}")


if __name__ == "__main__":
    main()
