"""Backtest the demand forecast models for one business and print the report.

    .venv\\Scripts\\python.exe -m scripts.forecast_report "Business name"
    .venv\\Scripts\\python.exe -m scripts.forecast_report "Business name" --save

Uses the same data and model code as the Forecast page. With --save, the report is also
written to docs/FORECAST_EVALUATION.md. Nothing is saved in the database.
"""

import argparse
from datetime import date
from pathlib import Path

from sqlalchemy import text

from app.analytics.sales import data_range
from app.ml import forecast as f
from app.ml import product_forecast as pf
from scripts.admin_database import APP_ROLE, get_admin_engine

REPORT = Path(__file__).resolve().parents[2] / "docs" / "FORECAST_EVALUATION.md"
LABELS = {"units": "Units", "value": "Order value (₹)"}


def pct(value) -> str:
    return "–" if value is None else f"{value:.1%}"


def mase(value) -> str:
    return "–" if value is None else f"{value:.2f}"


def number(value, measure) -> str:
    if value is None:
        return "–"
    return f"₹{value:,.0f}" if measure == "value" else f"{value:,.0f}"


def section(result: dict, measure: str) -> list[str]:
    names = {m.key: m.name for m in f.MODELS}
    rows = [("Total", result["total"])] + [(c["category"], c) for c in result["categories"]]
    total = result["total"]
    lines = [f"## {LABELS[measure]}", ""]
    if total["status"] == "tested":
        lines += [
            f"### Whole business: every model, {total['folds']} backtests from "
            f"{date.fromisoformat(total['first_test_day']):%d/%m/%Y}",
            "",
            "| Model | Kind | WAPE (daily) | MASE | 30-day total off by | 80% range held the actual |",
            "|---|---|---|---|---|---|",
            *[f"| {m['name']}{' **(used)**' if m['key'] == total['chosen_model'] else ''} | {m['kind']} | "
              f"{pct(m['wape'])} | {mase(m['mase'])} | "
              f"{pct(m['total_error'])} | {pct(m['coverage'])} |" for m in total["models"]],
            "",
        ]
    lines += [
        "### Each series: model used and the next 30 days",
        "",
        "| Series | Model used | WAPE (daily) | 30-day total off by | 80% range held | Next 30 days | 80% range |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, row in rows:
        used = next((m for m in row["models"] if m["key"] == row["chosen_model"]), None)
        nxt = row["next_30_days"]
        span = "untested" if nxt["low"] is None else f"{number(nxt['low'], measure)} – {number(nxt['high'], measure)}"
        lines.append(
            f"| {name} | {names[row['chosen_model']]} | {pct(used and used['wape'])} | "
            f"{pct(used and used['total_error'])} | {pct(used and used['coverage'])} | "
            f"{number(nxt['forecast'], measure)} | {span} |")
    lines.append("")
    return lines


def product_section(out: dict) -> list[str]:
    model, counts, rules = out["model"], out["counts"], out["rules"]
    names = {m.key: m.name for m in pf.MODELS}
    lines = [
        "## Products (weekly units)",
        "",
        f"- Weeks are 7-day blocks ending {date.fromisoformat(out['last_week_end']):%d/%m/%Y}. Forecast: the next "
        f"{out['weeks_ahead']} weeks.",
        f"- A product is forecast if it sold at least {rules['min_units_per_week']:g} unit a week on average over the "
        f"last {rules['min_history_weeks']} weeks (stockout weeks not counted) and has {rules['min_history_weeks']} "
        f"weeks of history: **{counts['forecast'] + counts['untested']} products**. "
        f"**{counts['insufficient_data']} products** are labelled \"insufficient data\" and show their average rate only.",
        ("- Stockout week: the product's sizes and colours were in stock on fewer than "
         f"{rules['in_stock_share']:.0%} of the days. Not scored; in a model's history it is replaced by the average of "
         "the 8 weeks before it." if out["stock_history_available"] else
         "- No daily stock history, so stockout weeks cannot be found and zero-sale weeks count as zero demand."),
        "- Baselines: 8-week average and last week. Candidates: exponential smoothing with a damped trend, TSB, and "
        "one gradient-boosting model trained across all products. One model is chosen for all products, by errors "
        "pooled across products.",
        "",
    ]
    if model["tested"]:
        lines += [
            f"### Every model, {model['folds']} backtests (4 weeks each), pooled across products",
            "",
            "| Model | Kind | WAPE (weekly) | MASE | 4-week total off by | 80% range held the actual |",
            "|---|---|---|---|---|---|",
            *[f"| {m['name']}{' **(used)**' if m['key'] == model['chosen_model'] else ''} | {m['kind']} | "
              f"{pct(m['wape'])} | {mase(m['mase'])} | {pct(m['total_error'])} | {pct(m['coverage'])} |"
              for m in model["models"]],
            "",
            f"{model['why']} MASE here compares with the average change from one week to the next.",
            "",
        ]
    else:
        lines += [model["why"], ""]
    top = [p for p in out["products"] if p["next_4_weeks"]][:10]
    lines += [
        f"### Top {len(top)} products by forecast ({names[model['chosen_model']]})",
        "",
        "| Product | Category | Average a week (last 26) | Next 4 weeks | 80% range |",
        "|---|---|---|---|---|",
        *[f"| {p['style_code']} {p['product_name']} | {p['category']} | {p['average_per_week']:.1f} | "
          f"{p['next_4_weeks']['forecast']:.0f} | "
          + ("untested" if p["next_4_weeks"]["low"] is None else
             f"{p['next_4_weeks']['low']:.0f} – {p['next_4_weeks']['high']:.0f}") + " |" for p in top],
        "",
    ]
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("business", help="Name of the business")
    parser.add_argument("--save", action="store_true", help="Also write docs/FORECAST_EVALUATION.md")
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
            # Read as the owner through the app's limited role, exactly as the page does.
            connection.execute(text(f"set local role {APP_ROLE}"))
            connection.execute(text("select set_config('app.user_id', :id, true)"), {"id": str(owner)})
            span = data_range(connection, org)
            demand = f.load_demand(connection, org)
            product_data = pf.load(connection, org)
        finally:
            transaction.rollback()

    if not span or demand.empty:
        raise SystemExit("This business has no customer orders yet.")
    first_day, last_day = span
    results = {measure: f.demand_forecast(demand, first_day, last_day, measure) for measure in f.MEASURES}
    products = pf.product_forecast(product_data, first_day, last_day)

    lines = [
        "# Demand forecast evaluation",
        "",
        f"Made on {date.today():%d/%m/%Y} by `scripts/forecast_report.py`."
        + (" **SYNTHETIC DEMO DATA**: these results describe made-up sales, not a real business." if is_demo else ""),
        "",
        "## Method",
        "",
        f"- Demand per day from customer orders, {first_day:%d/%m/%Y} to {last_day:%d/%m/%Y}. Cancelled items and "
        "platform purchase orders are left out. Order value includes GST and is before returns.",
        f"- Rolling backtests: from up to {f.MAX_FOLDS} start days, {f.STEP} days apart, each model forecasts the next "
        f"{f.HORIZON} days using only earlier days (at least {f.MIN_TRAIN} days of history).",
        "- Baselines: 28-day average and same day last week. Candidates: exponential smoothing with a damped trend "
        "(weekly pattern only when the data shows one) and TSB.",
        f"- A candidate is used only if its WAPE is at least {f.CLEARLY_BETTER_WAPE:.0%} lower than the best baseline's "
        "and its MASE is lower too. Otherwise the best baseline is used.",
        "- **WAPE:** total absolute daily error ÷ total actual demand. **MASE:** average daily error ÷ the average "
        "change from a day to the same day a week earlier in the history. Lower is better; for forecasts up to 30 "
        "days ahead, values above 1 are normal. **30-day total off by:** "
        "how far the forecast 30-day total was from the actual total, averaged over backtests.",
        f"- 80% ranges come from the used model's own backtest errors, scaled by the demand level before each start. "
        f"\"Held the actual\" checks each backtest against a range built only from earlier backtests (from the "
        f"{f.EARLIER_FOLDS + 1}th on), so it is an honest test. Close to 80% is right.",
        "- 18 months is less than two yearly cycles, so the models do not know the yearly season (for example a "
        "festive peak followed by a quieter month).",
        "",
        *section(results["units"], "units"),
        *section(results["value"], "value"),
        *product_section(products),
        "## Reading these numbers",
        "",
        "- One category sells only a few units a day, so daily errors are large even for a good model. The 30-day total "
        "is the more useful number for planning stock.",
        "- Results on synthetic data show that the method works end to end, not how accurate it will be on real sales.",
        "",
    ]
    report = "\n".join(lines)
    print(report)
    if args.save:
        REPORT.write_text(report, encoding="utf-8")
        print(f"Saved to {REPORT}")


if __name__ == "__main__":
    main()
