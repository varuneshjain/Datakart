"""Rule-based recommendations built from reports that are already calculated and tested.

Every recommendation has the six parts the brief asks for: a title, the reason, the numbers
behind it, the expected impact, a confidence level and a suggested action. The rules only
read numbers from the stock plan, the forecasts, the pricing report and the churn report;
no number is made up here, and nothing is ever carried out automatically.

The seven kinds:
    restock             stock is out or at the reorder point
    produce_more        a product that makes money is selling clearly more than before
    produce_less        far more stock than demand needs
    price_review        profitable, but the price is close to break-even
    poor_profitability  each unit loses money
    category_demand     a category is selling clearly more than before
    retention           high-value customers at high risk of not ordering again

Conflicts: advice that would work against other advice for the same product is held back
with the reason (for example, making more of a product that loses money on every unit).
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

MAX_PER_KIND = 10
SNOOZE_DAYS = 30          # a decided recommendation stays out of the open list this long
RISING = 0.25             # 8-week units up by at least 25% on the 8 weeks before
FALLING = -0.25
MIN_UNITS_8_WEEKS = 16    # units in the last 8 weeks before a product trend counts
CATEGORY_RISING = 0.20    # 30-day units up by at least 20% on the 30 days before
MIN_CATEGORY_UNITS = 30
VERY_OVERSTOCKED = 2      # days of stock above this many times the overstock limit
HIGH_RETURN_SHARE = 0.20  # returns and RTO take over 20% of revenue
TOP_SPENDERS = 0.75       # retention: customers above this share of active spend (75th percentile)

KINDS = ("restock", "poor_profitability", "produce_more", "produce_less", "price_review",
         "category_demand", "retention")
LEVELS = ("Low", "Medium", "High")


@dataclass
class Recommendation:
    kind: str
    subject: str           # product code, category name or group name
    subject_name: str
    title: str
    reason: str
    metrics: list[dict]
    impact: str
    impact_value: float | None
    confidence: str
    confidence_why: str
    action: str
    conflicts: list[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.subject}"

    def as_dict(self) -> dict:
        return {"key": self.key, "kind": self.kind, "subject": self.subject, "subject_name": self.subject_name,
                "title": self.title, "reason": self.reason, "metrics": self.metrics, "impact": self.impact,
                "impact_value": self.impact_value, "confidence": self.confidence,
                "confidence_why": self.confidence_why, "action": self.action, "conflicts": self.conflicts}


def metric(label: str, value, unit: str) -> dict:
    """One supporting number. unit: units, rupees, percent (a share, 0.25 = 25%), days, count, text."""
    return {"label": label, "value": value, "unit": unit}


def rupees(value: float) -> str:
    """Whole rupees with Indian digit grouping, as the app shows them: ₹9,78,277."""
    sign = "-" if value < 0 else ""
    digits = f"{abs(value):.0f}"
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        digits = ",".join(([head] if head else []) + groups) + "," + tail
    return f"{sign}₹{digits}"


def lower(level: str) -> str:
    return LEVELS[max(0, LEVELS.index(level) - 1)]


def trend(history: list[dict]) -> tuple[float, float, float | None]:
    """Units in the last 8 weeks, the 8 before, and the change, from weekly history.
    Stockout weeks and weeks before the first sale are left out of both sums."""
    weeks = [h for h in history if h["units"] is not None and not h["stockout"]]
    last, before = weeks[-8:], weeks[-16:-8]
    now, then = sum(h["units"] for h in last), sum(h["units"] for h in before)
    if len(last) < 8 or len(before) < 8 or then <= 0:
        return now, then, None
    return now, then, now / then - 1


def forecast_note(product: dict, last_8_weeks: float) -> str:
    """How the product forecast compares with the recent weekly rate, in plain words."""
    nxt = product.get("next_4_weeks")
    if not nxt:
        return ""
    weekly, recent = nxt["forecast"] / 4, last_8_weeks / 8
    if weekly < recent * 0.8:
        return (f" The forecast expects about {weekly:.1f} a week, less than the recent {recent:.1f}, because it "
                "also weighs older, slower weeks: check that the rise is lasting.")
    return f" The forecast expects about {weekly:.1f} a week for the next 4 weeks."


def forecast_confidence(product: dict, model: dict) -> tuple[str, str]:
    """Confidence in product-level advice, from how the product forecast did in backtests."""
    if product.get("status") != "forecast" or not model.get("tested"):
        return "Low", "This product has too little sales history for a tested forecast."
    used = next((m for m in model["models"] if m["key"] == model["chosen_model"]), None)
    error = used and used["total_error"]
    if error is None:
        return "Low", "The forecast could not be tested."
    if error < 0.3:
        return "High", f"Product forecasts missed the 4-week total by {error:.0%} on average in backtests."
    if error < 0.6:
        return "Medium", f"Product forecasts missed the 4-week total by {error:.0%} on average in backtests."
    return "Low", f"Product forecasts missed the 4-week total by {error:.0%} on average in backtests."


def sales_confidence(units: int) -> tuple[str, str]:
    if units >= 50:
        return "High", f"Based on {units} units sold in the period."
    if units >= 20:
        return "Medium", f"Based on {units} units sold in the period."
    return "Low", f"Based on only {units} units sold in the period."


def build(stock: dict, products: dict, pricing: dict, demand: dict | None, churn: dict | None) -> dict:
    """All recommendations, before decisions. Returns open advice and advice held back by conflicts.

    stock     inventory.plan(...) output
    products  product_forecast.product_forecast(...) output
    pricing   pricing_report(...) output for the last 90 days
    demand    forecast.demand_forecast(..., "units") output, or None
    churn     the churn report (levels, customers, model), or None
    """
    lead = stock["settings"]["lead_time_days"]
    by_stock = {p["style_code"]: p for p in stock["products"]}
    by_forecast = {p["style_code"]: p for p in products["products"]}
    by_price = {p["style_code"]: p for p in pricing["products"]}
    losing = {code for code, p in by_price.items() if p["status"] in ("below_break_even", "never_profitable")}
    out: list[Recommendation] = []
    held: list[dict] = []

    # Poor profitability: each unit loses money.
    for code in losing:
        p = by_price[code]
        returns_share = 1 - p["kept_share"] if p["kept_share"] is not None else 0
        level, why = sales_confidence(p["units"])
        if p["status"] == "never_profitable":
            reason = ("GST, returns and commission take the whole price, so no price covers the costs "
                      "while those shares stay the same.")
            action = "Check the commission rate and the returns for this product before selling more of it."
        else:
            reason = (f"Each unit lost about {rupees(-p['profit_per_unit'])} in the last 90 days: the average price "
                      f"was {rupees(p['average_price'])} but covering its costs needs {rupees(p['break_even_price'])}.")
            if returns_share > HIGH_RETURN_SHARE:
                action = (f"Returns and RTO take {returns_share:.0%} of revenue. Look at why customers return it "
                          f"(size chart, photos, quality), and do not discount it below {rupees(p['break_even_price'])}.")
            else:
                action = (f"Raise the selling price to at least {rupees(p['break_even_price'])} (MRP "
                          f"{rupees(p['list_price'])}) by giving smaller discounts, or lower its product or shipping cost.")
        out.append(Recommendation(
            kind="poor_profitability", subject=code, subject_name=p["product_name"],
            title=f"{code} loses money on each unit",
            reason=reason,
            metrics=[metric("Average price", p["average_price"], "rupees"),
                     metric("Break-even price", p["break_even_price"], "rupees"),
                     metric("Profit a unit", p["profit_per_unit"], "rupees"),
                     metric("Returns and RTO", returns_share, "percent"),
                     metric("Commission", p["commission_share"], "percent"),
                     metric("Units in 90 days", p["units"], "units")],
            impact=f"{rupees(-p['profit'])} lost on this product in the last 90 days, before advertising.",
            impact_value=-p["profit"], confidence=level, confidence_why=why, action=action))

    # Restock: out of stock or at the reorder point.
    for s in stock["products"]:
        if s["status"] not in ("out_of_stock", "reorder"):
            continue
        code, daily = s["style_code"], s["daily_demand"]
        price = (by_price.get(code) or {}).get("average_price")
        short = max(0.0, daily * lead - s["on_hand"])
        level, why = forecast_confidence(by_forecast.get(code, {}), products["model"])
        if s["method"] == "minimum":
            level, why = "Low", "This product sells slowly, so its stock level is a simple minimum, not a forecast."
        rec = Recommendation(
            kind="restock", subject=code, subject_name=s["product_name"],
            title=f"Restock {code}" + (" now: it is out of stock" if s["status"] == "out_of_stock" else ""),
            reason=(f"No units left, and about {daily * 7:.1f} sell a week." if s["status"] == "out_of_stock" else
                    f"{s['on_hand']} units left, at or below the reorder point of {s['reorder_point']}. At "
                    f"{daily:.2f} a day they last about {s['days_of_cover']:.0f} days; new stock takes about {lead:g} days."),
            metrics=[metric("On hand", s["on_hand"], "units"),
                     metric("Expected a day", daily, "units"),
                     metric("Reorder point", s["reorder_point"], "units"),
                     metric("Days of stock", s["days_of_cover"], "days"),
                     metric("Sizes or colours sold out", ", ".join(s["variants_out"]) or "None", "text")],
            impact=(f"About {short:.0f} units ({rupees(short * price)}) of sales could be missed before new stock "
                    "arrives." if short >= 1 and price else
                    "Keeps stock above the safety level until new stock arrives."),
            impact_value=short * price if short >= 1 and price else 0.0,
            confidence=level, confidence_why=why,
            action=(f"Order about {s['suggested_order']} units: enough to reach the reorder point plus 4 weeks of "
                    f"demand." + (f" Start with the sold-out sizes: {', '.join(s['variants_out'])}."
                                  if s["variants_out"] else "")))
        if code in losing:
            rec.conflicts.append("This product loses money on each unit. Fix the price or costs before ordering much more.")
            rec.confidence = lower(rec.confidence)
        out.append(rec)

    # Produce more / produce less, from the 8-week trend and the stock position.
    for f in products["products"]:
        code = f["style_code"]
        s, p = by_stock.get(code), by_price.get(code)
        now, then, change = trend(f["history"])
        if change is None or s is None:
            continue
        if change >= RISING and now >= MIN_UNITS_8_WEEKS:
            extra = now - then
            per_unit = (p or {}).get("profit_per_unit")
            level, why = forecast_confidence(f, products["model"])
            rec = Recommendation(
                kind="produce_more", subject=code, subject_name=f["product_name"],
                title=f"Make more {code}: sales are up {change:.0%}",
                reason=(f"{now:.0f} units sold in the last 8 weeks against {then:.0f} in the 8 weeks before."
                        + forecast_note(f, now)),
                metrics=[metric("Units, last 8 weeks", now, "units"),
                         metric("Units, 8 weeks before", then, "units"),
                         metric("Change", change, "percent"),
                         metric("On hand", s["on_hand"], "units"),
                         metric("Days of stock", s["days_of_cover"], "days"),
                         metric("Profit a unit", per_unit, "rupees")],
                impact=(f"If the higher rate holds, about {extra:.0f} more units in 8 weeks"
                        + (f", worth about {rupees(extra * per_unit)} in profit." if per_unit and per_unit > 0 else ".")),
                impact_value=extra * per_unit if per_unit and per_unit > 0 else 0.0,
                confidence=level, confidence_why=why,
                action=(f"Plan production for the higher rate: about {now / 8:.1f} units a week instead of "
                        f"{then / 8:.1f}. Keep an eye on sizes: {', '.join(s['variants_out'])} already sold out."
                        if s["variants_out"] else
                        f"Plan production for the higher rate: about {now / 8:.1f} units a week instead of {then / 8:.1f}."))
            if p and p["status"] == "thin":
                rec.conflicts.append(f"Its price is only {p['headroom']:.0%} above break-even, so more units add little "
                                     "profit. See the price review for this product.")
            if code in losing:
                held.append({**rec.as_dict(), "held_because": "It loses money on each unit, so making more would lose "
                                                              "more. See the profitability advice first."})
            elif s["status"] == "overstock":
                held.append({**rec.as_dict(), "held_because": f"Stock already lasts about {s['days_of_cover']:.0f} days "
                                                              "at the expected rate, so there is no need to make more yet."})
            else:
                out.append(rec)
        overstock_limit = stock["settings"]["overstock_days"]
        very = s["status"] == "overstock" and (s["days_of_cover"] is None
                                               or s["days_of_cover"] > VERY_OVERSTOCKED * overstock_limit)
        falling = s["status"] == "overstock" and change is not None and change <= FALLING
        if very or falling:
            nxt = f.get("next_4_weeks") or {}
            high = nxt.get("high")
            # High confidence when even the top of the forecast range would not use the stock up in time.
            sure = high is not None and high > 0 and s["on_hand"] / (high / 28) > overstock_limit
            level = "High" if sure else "Medium"
            why = ("Even at the top of the forecast range, the stock would last over "
                   f"{overstock_limit} days." if sure else
                   "At the expected rate the stock lasts too long, but a busier month could use more of it.")
            headroom = (p or {}).get("max_discount")
            out.append(Recommendation(
                kind="produce_less", subject=code, subject_name=f["product_name"],
                title=f"Make less {code}: about {s['excess_units']} units more than needed",
                reason=(f"{s['on_hand']} units on hand last about "
                        + (f"{s['days_of_cover']:.0f} days" if s["days_of_cover"] is not None else "forever: none sold")
                        + f" at the expected rate"
                        + (f", and sales fell {abs(change):.0%} over the last 8 weeks." if falling else ".")),
                metrics=[metric("On hand", s["on_hand"], "units"),
                         metric("Days of stock", s["days_of_cover"], "days"),
                         metric("Extra units", s["excess_units"], "units"),
                         metric("Change, last 8 weeks", change, "percent"),
                         metric("Largest discount before a loss", headroom, "percent")],
                impact=f"{rupees(s['excess_value'] or 0)} of stock (at cost) beyond {overstock_limit} days of demand.",
                impact_value=s["excess_value"] or 0.0, confidence=level, confidence_why=why,
                action=("Pause new production and reorders for this product until the stock comes down"
                        + (f". If you run an offer, keep the discount under {headroom:.0%} off MRP so each unit still "
                           "makes money." if headroom and headroom > 0 else ".")))
            )

    # Price review: profitable, but close to break-even.
    for p in pricing["products"]:
        if p["status"] != "thin":
            continue
        level, why = sales_confidence(p["units"])
        # What 1% more on the price adds to each unit's profit: the share of each rupee left after
        # returns, RTO, GST and commission (the same share the break-even price uses).
        kept_per_rupee = p["net_sales"] / p["revenue"] - (p["commission_share"] or 0)
        per_rupee_profit = p["average_price"] * 0.01 * kept_per_rupee
        sens = p["sensitivity"]
        note = ""
        if sens["status"] == "clear":
            note = " Sales of this product do react to price, so change it in small steps and watch the units."
        elif sens["status"] == "unclear":
            note = " No clear link between its price and sales was found, so a small rise may cost few sales."
        out.append(Recommendation(
            kind="price_review", subject=p["style_code"], subject_name=p["product_name"],
            title=f"Review the price of {p['style_code']}: only {p['headroom']:.0%} above break-even",
            reason=(f"The average price of {rupees(p['average_price'])} is {p['headroom']:.0%} above the break-even "
                    f"price of {rupees(p['break_even_price'])}, after an average discount of {p['discount']:.0%} off MRP."),
            metrics=[metric("Average price", p["average_price"], "rupees"),
                     metric("Break-even price", p["break_even_price"], "rupees"),
                     metric("Room to cut", p["headroom"], "percent"),
                     metric("Discount now", p["discount"], "percent"),
                     metric("Margin", p["margin"], "percent"),
                     metric("Units in 90 days", p["units"], "units")],
            impact=(f"Each 1% higher average price would add about {rupees(per_rupee_profit)} a unit, about "
                    f"{rupees(per_rupee_profit * p['units'])} over the last 90 days' units if sales held."),
            impact_value=per_rupee_profit * p["units"], confidence=level, confidence_why=why,
            action=("Avoid deeper discounts on this product and consider a slightly smaller discount." + note)))

    # Category demand rising: last 30 days against the 30 before, from daily units.
    if demand:
        for c in demand["categories"]:
            days = [h["actual"] for h in c["history"]]
            if len(days) < 60:
                continue
            now, then = sum(days[-30:]), sum(days[-60:-30])
            if then <= 0 or now < MIN_CATEGORY_UNITS or now / then - 1 < CATEGORY_RISING:
                continue
            change = now / then - 1
            nxt = c["next_30_days"]
            used = next((m for m in c["models"] if m["key"] == c["chosen_model"]), None)
            if c["status"] != "tested" or used is None or used["total_error"] is None:
                level, why = "Low", "The category forecast is untested."
            elif used["total_error"] < 0.3:
                level, why = "High", f"Its forecasts missed the 30-day total by {used['total_error']:.0%} in backtests."
            else:
                level, why = "Medium", f"Its forecasts missed the 30-day total by {used['total_error']:.0%} in backtests."
            span = (f" (80% range {nxt['low']:.0f} to {nxt['high']:.0f})"
                    if nxt["low"] is not None and nxt["high"] is not None else "")
            out.append(Recommendation(
                kind="category_demand", subject=c["category"], subject_name=c["category"],
                title=f"{c['category']}: demand is up {change:.0%}",
                reason=f"{now:.0f} units sold in the last 30 days against {then:.0f} in the 30 days before.",
                metrics=[metric("Units, last 30 days", now, "units"),
                         metric("Units, 30 days before", then, "units"),
                         metric("Change", change, "percent"),
                         metric("Forecast, next 30 days", nxt["forecast"], "units")],
                impact=f"The forecast for the next 30 days is {nxt['forecast']:.0f} units{span}.",
                impact_value=None, confidence=level, confidence_why=why,
                action=(f"Check stock of the best sellers in {c['category']} against the forecast, and plan production "
                        "for the higher demand. A festive or sale month can lift demand for a while, so confirm "
                        "it is still rising before committing to a big batch.")))

    # Retention: high-value customers at high risk.
    if churn and churn.get("customers"):
        active = churn["customers"]
        spends = sorted(c["spend_365"] for c in active)
        cut = spends[int(len(spends) * TOP_SPENDERS)] if spends else 0
        risky = [c for c in active if c["level"] == "High" and c["spend_365"] >= cut]
        if risky:
            model = churn.get("model") or {}
            shown = bool(model.get("shown"))
            total = sum(c["spend_365"] for c in risky)
            expected = sum(c["spend_365"] * c["probability"] for c in risky if c["probability"] is not None)
            if shown:
                pr_auc = ((model.get("metrics") or {}).get(model.get("chosen_model")) or {}).get("pr_auc")
                level = "High" if pr_auc is not None and pr_auc >= 0.8 else "Medium"
                why = ("The churn model beat the simple rule when tested"
                       + (f" (PR-AUC {pr_auc:.2f})." if pr_auc is not None else "."))
            else:
                level, why = "Low", "The churn model did not beat a simple days-since-last-order rule, so the rule is used."
            out.append(Recommendation(
                kind="retention", subject="high-value-at-risk", subject_name="High-value customers",
                title=f"Win back {len(risky)} high-value customers at high risk",
                reason=(f"{len(risky)} customers in the top quarter by spend are at high risk of not ordering in the "
                        f"next 90 days. On average their last order was "
                        f"{sum(c['recency_days'] for c in risky) / len(risky):.0f} days ago."),
                metrics=[metric("Customers", len(risky), "count"),
                         metric("Their spend, last 365 days", total, "rupees"),
                         metric("Spend at least", cut, "rupees")],
                impact=(f"{rupees(total)} of yearly spend from these customers"
                        + (f"; about {rupees(expected)} of it is at risk by the model's estimate." if expected else ".")),
                impact_value=expected or total, confidence=level, confidence_why=why,
                action=("Reach them with a reminder or an offer through the channels each marketplace allows, "
                        "starting with the biggest spenders. The list is on Customers, Churn risk, High risk.")))

    return {"recommendations": out, "held_back": held}


def latest_decisions(rows: list[dict]) -> dict[str, dict]:
    """The latest decision for each recommendation key. `rows` come newest first."""
    latest: dict[str, dict] = {}
    for row in rows:
        latest.setdefault(row["recommendation_key"], row)
    return latest


def arrange(built: dict, decisions: list[dict], now: datetime) -> dict:
    """Split recommendations into open and decided, keep at most MAX_PER_KIND open per kind,
    biggest impact first, and attach any earlier decision."""
    latest = latest_decisions(decisions)
    open_, decided = [], []
    for rec in built["recommendations"]:
        item = rec.as_dict()
        last = latest.get(rec.key)
        item["previous_decision"] = None
        if last:
            item["previous_decision"] = {"decision": last["decision"], "decided_at": last["decided_at"].isoformat(),
                                         "note": last["note"]}
            recent = now - last["decided_at"] < timedelta(days=SNOOZE_DAYS)
            if last["decision"] in ("accepted", "dismissed") and recent:
                decided.append(item)
                continue
        open_.append(item)

    order = {kind: i for i, kind in enumerate(KINDS)}
    rank = {level: i for i, level in enumerate(reversed(LEVELS))}
    open_.sort(key=lambda r: (order[r["kind"]], -(r["impact_value"] or 0), rank[r["confidence"]], r["subject"]))
    shown, more = [], {}
    for kind in KINDS:
        of_kind = [r for r in open_ if r["kind"] == kind]
        shown.extend(of_kind[:MAX_PER_KIND])
        if len(of_kind) > MAX_PER_KIND:
            more[kind] = len(of_kind) - MAX_PER_KIND
    counts = {kind: sum(r["kind"] == kind for r in open_) for kind in KINDS}
    return {"open": shown, "more": more, "counts": counts, "decided": decided, "held_back": built["held_back"]}

