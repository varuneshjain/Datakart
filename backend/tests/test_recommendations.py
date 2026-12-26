"""Recommendation rules, conflicts, and how decisions move advice out of the open list."""

from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.api.v1.recommendations import DecisionIn
from app.recommendations import engine

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def weeks(before: float, now: float) -> list[dict]:
    """16 weeks of history: 8 weeks at `before` a week, then 8 at `now` a week."""
    return [{"week_end": f"w{i}", "units": before if i < 8 else now, "stockout": False} for i in range(16)]


def forecast_product(code: str, before: float = 4, now: float = 4, next_4: float = 16, high: float = 24) -> dict:
    return {"style_code": code, "product_name": f"Product {code}", "category": "Jeans", "status": "forecast",
            "history": weeks(before, now), "next_4_weeks": {"forecast": next_4, "low": 8, "high": high}}


def stock_row(code: str, status: str = "ok", on_hand: int = 50, daily: float = 0.5, cover: float | None = 100,
              excess: int | None = None, excess_value: float | None = None) -> dict:
    return {"style_code": code, "product_name": f"Product {code}", "status": status, "on_hand": on_hand,
            "daily_demand": daily, "reorder_point": 10, "days_of_cover": cover, "suggested_order": 20,
            "variants_out": [], "method": "formula", "excess_units": excess, "excess_value": excess_value}


def price_row(code: str, status: str = "ok", units: int = 60, profit: float = 6000.0) -> dict:
    return {"style_code": code, "product_name": f"Product {code}", "category": "Jeans", "status": status,
            "units": units, "revenue": 60_000.0, "net_sales": 54_000.0, "profit": profit,
            "average_price": 1000.0, "list_price": 1500.0, "discount": 1 / 3, "break_even_price": 900.0,
            "headroom": 0.1 if status == "ok" else 0.05, "max_discount": 0.4, "margin": 0.1,
            "profit_per_unit": profit / units, "kept_share": 0.95, "commission_share": 0.15,
            "sensitivity": {"status": "not_enough_data"}}


MODEL = {"tested": True, "chosen_model": "tsb", "models": [{"key": "tsb", "total_error": 0.25}]}


def run(stock=(), products=(), pricing=(), demand=None, churn=None) -> dict:
    return engine.build(
        {"settings": {"lead_time_days": 14, "overstock_days": 90}, "products": list(stock)},
        {"model": MODEL, "products": list(products)},
        {"products": list(pricing)}, demand, churn)


def kinds(built: dict) -> dict[str, list[engine.Recommendation]]:
    out: dict[str, list] = {}
    for rec in built["recommendations"]:
        out.setdefault(rec.kind, []).append(rec)
    return out


def test_every_recommendation_has_the_six_parts() -> None:
    built = run(stock=[stock_row("A", "reorder", on_hand=8, cover=16), stock_row("B")],
                products=[forecast_product("A"), forecast_product("B", before=4, now=8)],
                pricing=[price_row("A"), price_row("B")])
    assert built["recommendations"]
    for rec in built["recommendations"]:
        for part in ("title", "reason", "impact", "confidence", "action"):
            assert getattr(rec, part)
        assert rec.metrics and rec.confidence in engine.LEVELS


def test_restock_of_a_loss_maker_is_flagged_and_less_certain() -> None:
    built = run(stock=[stock_row("A", "out_of_stock", on_hand=0, cover=0)], products=[forecast_product("A")],
                pricing=[price_row("A", "below_break_even", profit=-1200.0)])
    restock = kinds(built)["restock"][0]
    assert restock.conflicts and "loses money" in restock.conflicts[0]
    assert restock.confidence == "Medium"  # High from the forecast, lowered by the conflict
    assert restock.impact_value == pytest.approx(0.5 * 14 * 1000)  # 7 units short at ₹1,000
    assert "poor_profitability" in kinds(built)


def test_making_more_is_held_back_when_it_loses_money_or_stock_is_plenty() -> None:
    rising = [forecast_product("LOSS", 4, 8), forecast_product("FULL", 4, 8), forecast_product("GOOD", 4, 8)]
    built = run(stock=[stock_row("LOSS"), stock_row("FULL", "overstock", cover=200), stock_row("GOOD")],
                products=rising,
                pricing=[price_row("LOSS", "below_break_even", profit=-600.0), price_row("FULL"), price_row("GOOD")])
    assert [r.subject for r in kinds(built)["produce_more"]] == ["GOOD"]
    held = {h["subject"]: h["held_because"] for h in built["held_back"]}
    assert "loses money" in held["LOSS"] and "no need to make more" in held["FULL"]


def test_a_thin_margin_adds_a_note_to_making_more() -> None:
    built = run(stock=[stock_row("A")], products=[forecast_product("A", 4, 8)], pricing=[price_row("A", "thin")])
    assert kinds(built)["produce_more"][0].conflicts


def test_small_or_flat_sales_are_not_a_rise() -> None:
    built = run(stock=[stock_row("A"), stock_row("B")],
                products=[forecast_product("A", 1, 1.9), forecast_product("B", 4, 4.5)],
                pricing=[price_row("A"), price_row("B")])
    assert "produce_more" not in kinds(built)  # A sold under 16 units in 8 weeks; B rose only 12%


def test_produce_less_is_sure_only_if_even_high_demand_leaves_too_much_stock() -> None:
    built = run(stock=[stock_row("SURE", "overstock", on_hand=500, cover=400, excess=455, excess_value=200000.0),
                       stock_row("MAYBE", "overstock", on_hand=60, cover=200, excess=20, excess_value=9000.0)],
                products=[forecast_product("SURE", high=40), forecast_product("MAYBE", high=40)],
                pricing=[price_row("SURE"), price_row("MAYBE")])
    less = {r.subject: r for r in kinds(built)["produce_less"]}
    assert less["SURE"].confidence == "High"     # 500 units at 40 per 4 weeks: 350 days
    assert less["MAYBE"].confidence == "Medium"  # 60 units at 40 per 4 weeks: 42 days
    assert less["SURE"].impact_value == 200000.0


def test_price_review_impact_uses_what_each_rupee_leaves() -> None:
    built = run(pricing=[price_row("A", "thin", units=60, profit=1800.0)])
    review = kinds(built)["price_review"][0]
    # (54,000 ÷ 60,000 − 0.15) × ₹1,000 × 1% = ₹7.50 a unit, × 60 units.
    assert review.impact_value == pytest.approx(7.5 * 60)


def test_category_demand_needs_a_clear_and_large_enough_rise() -> None:
    def category(name, before, now):
        history = [{"day": f"d{i}", "actual": before if i < 30 else now} for i in range(60)]
        return {"category": name, "history": history, "status": "tested", "chosen_model": "tsb",
                "models": [{"key": "tsb", "total_error": 0.2}],
                "next_30_days": {"forecast": now * 30, "low": None, "high": None}}

    demand = {"categories": [category("Up", 1.0, 1.5), category("Flat", 1.0, 1.1), category("Small", 0.5, 0.9)]}
    found = kinds(run(demand=demand)).get("category_demand", [])
    assert [r.subject for r in found] == ["Up"] and found[0].confidence == "High"


def test_retention_takes_high_risk_customers_from_the_top_quarter_of_spend() -> None:
    customers = [{"level": "High" if i % 2 else "Low", "spend_365": float(i * 100), "probability": 0.8,
                  "recency_days": 150} for i in range(1, 21)]
    churn = {"customers": customers, "model": {"shown": True, "chosen_model": "lr", "metrics": {"lr": {"pr_auc": 0.9}}}}
    rec = kinds(run(churn=churn))["retention"][0]
    # Top quarter: spend of at least ₹1,600 (the 16th of 20). High risk among them: 17 and 19.
    assert rec.metrics[0]["value"] == 2 and rec.confidence == "High"
    assert rec.impact_value == pytest.approx((1700 + 1900) * 0.8)


def test_decisions_move_advice_out_of_the_open_list_for_a_while() -> None:
    built = run(stock=[stock_row(c, "reorder", on_hand=8, cover=16) for c in ("A", "B", "C", "D")],
                products=[forecast_product(c) for c in "ABCD"], pricing=[price_row(c) for c in "ABCD"])

    def decision(code, kind, days_ago):
        return {"recommendation_key": f"restock:{code}", "decision": kind, "note": None,
                "decided_at": NOW - timedelta(days=days_ago)}

    rows = [decision("A", "dismissed", 2), decision("B", "accepted", 40), decision("C", "reopened", 1),
            decision("C", "dismissed", 3)]  # newest first: C was dismissed, then reopened
    arranged = engine.arrange(built, rows, NOW)
    open_codes = {r["subject"] for r in arranged["open"] if r["kind"] == "restock"}
    assert open_codes == {"B", "C", "D"}
    assert [r["subject"] for r in arranged["decided"]] == ["A"]
    b = next(r for r in arranged["open"] if r["subject"] == "B")
    assert b["previous_decision"]["decision"] == "accepted"  # older than 30 days, so back in the open list


def test_open_list_keeps_the_biggest_impact_per_kind() -> None:
    stock = [stock_row(f"P{i}", "overstock", on_hand=500, cover=400, excess=400, excess_value=float(i * 1000))
             for i in range(13)]
    built = run(stock=stock, products=[forecast_product(f"P{i}") for i in range(13)])
    arranged = engine.arrange(built, [], NOW)
    less = [r for r in arranged["open"] if r["kind"] == "produce_less"]
    assert len(less) == engine.MAX_PER_KIND and arranged["more"]["produce_less"] == 3
    assert less[0]["subject"] == "P12"


def test_rupees_use_indian_grouping() -> None:
    assert engine.rupees(978277) == "₹9,78,277" and engine.rupees(-2474.4) == "-₹2,474"


def test_a_decision_key_must_match_its_kind() -> None:
    good = {"organization_id": "00000000-0000-0000-0000-000000000001", "recommendation_key": "restock:A",
            "kind": "restock", "title": "Restock A", "decision": "accepted"}
    assert DecisionIn(**good).note is None
    with pytest.raises(ValidationError):
        DecisionIn(**{**good, "recommendation_key": "price_review:A"})
    with pytest.raises(ValidationError):
        DecisionIn(**{**good, "recommendation_key": "restock:"})
    with pytest.raises(ValidationError):
        DecisionIn(**{**good, "decision": "done"})
