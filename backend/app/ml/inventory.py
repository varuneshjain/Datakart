"""Reorder points, safety stock, and stockout and overstock alerts per product (style).

Formulas (docs/IMPLEMENTATION_PLAN.md, section 9.4):
    safety stock  = z × √(L × σd² + d² × σL²)
    reorder point = d × L + safety stock
d is expected daily demand (from the product forecast), σd the standard deviation of daily
demand over in-stock days of the last 26 weeks, L the lead time in days, σL its standard
deviation, and z the service-level factor (1.65 for 95%).

Products without a forecast (slow sellers) get a simple minimum stock level instead, because
the formula is unreliable for them: twice the average demand over one lead time, at least 1.

Lead time is not in the data yet, so it is a setting. A business can save its own settings
(table app.stock_settings, migration 0007); without them the defaults below are used. A page can
also try other values for one view without saving them.
"""

import math
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
from sqlalchemy import text

from app.ml.product_forecast import IN_STOCK_SHARE, MIN_HISTORY_WEEKS

DEMAND_DAYS = MIN_HISTORY_WEEKS * 7
ORDER_COVER_DAYS = 28  # a suggested order also covers 4 weeks of demand beyond the reorder point
MINIMUM_LEAD_TIMES = 2


@dataclass(frozen=True)
class Settings:
    lead_time_days: float = 14
    lead_time_sd_days: float = 4
    service_level: float = 95.0  # percent
    overstock_days: int = 90

    @property
    def z(self) -> float:
        from scipy.stats import norm

        return float(norm.ppf(self.service_level / 100))


SAVED = """
select s.lead_time_days, s.lead_time_sd_days, s.service_level, s.overstock_days, s.updated_at,
       coalesce(p.full_name, 'A former member') as updated_by
from app.stock_settings s
left join app.profiles p on p.id = s.updated_by
where s.organization_id = :org
"""


def saved_settings(session, organization_id) -> tuple[Settings, dict | None]:
    """The business's saved settings, or the defaults if it has saved none.

    The second value says who saved them and when (None when nothing is saved)."""
    row = session.execute(text(SAVED), {"org": organization_id}).mappings().first()
    if row is None:
        return Settings(), None
    settings = Settings(float(row["lead_time_days"]), float(row["lead_time_sd_days"]),
                        float(row["service_level"]), int(row["overstock_days"]))
    return settings, {"updated_at": row["updated_at"].isoformat(), "updated_by": row["updated_by"]}


def choose_settings(session, organization_id, **given) -> tuple[Settings, dict]:
    """Saved (or default) settings, with any value given for this view used instead.

    Returns the settings and a note for the page: where they came from and whether this view
    differs from them."""
    base, saved = saved_settings(session, organization_id)
    chosen = replace(base, **{key: value for key, value in given.items() if value is not None})
    return chosen, {"source": "saved" if saved else "default", "changed_here": chosen != base}


STOCK = """
with latest_cost as (
    select distinct on (variant_id) variant_id, unit_cost
    from app.variant_costs
    where organization_id = :org
    order by variant_id, effective_from desc
)
select p.style_code, v.sku, v.size, v.colour,
       coalesce(sum(i.on_hand), 0) as on_hand,
       max(i.updated_at) as updated_at,
       max(k.unit_cost) as unit_cost,
       bool_or(i.variant_id is not null) as counted
from app.product_variants v
join app.products p on p.organization_id = v.organization_id and p.id = v.product_id
left join app.inventory i on i.organization_id = v.organization_id and i.variant_id = v.id
left join latest_cost k on k.variant_id = v.id
where v.organization_id = :org and v.is_active
group by p.style_code, v.sku, v.size, v.colour
order by p.style_code, v.sku
"""


def load_stock(session, organization_id) -> pd.DataFrame:
    rows = session.execute(text(STOCK), {"org": organization_id}).mappings().all()
    frame = pd.DataFrame(rows, columns=["style_code", "sku", "size", "colour", "on_hand", "updated_at",
                                        "unit_cost", "counted"])
    frame["on_hand"] = frame["on_hand"].astype(int)
    frame["unit_cost"] = frame["unit_cost"].astype(float)
    return frame


def daily_spread(data: dict, last_day) -> dict[str, float]:
    """Standard deviation of each product's daily units over in-stock days of the last 26 weeks."""
    start = pd.Timestamp(last_day) - pd.Timedelta(days=DEMAND_DAYS - 1)
    days = pd.date_range(start, pd.Timestamp(last_day), freq="D")
    units = data["units"][data["units"]["day"] >= start]
    table = units.pivot_table(index="day", columns="style_code", values="units", aggfunc="sum")
    table = table.reindex(days, fill_value=0).fillna(0)
    stock = data["stock"][data["stock"]["day"] >= start]
    if not stock.empty:
        share = stock.pivot_table(index="day", columns="style_code", values="in_stock_share").reindex(days)
        share = share.reindex(columns=table.columns)
        table = table.where(share.isna() | (share >= IN_STOCK_SHARE))
    return {style: float(np.nanstd(table[style].to_numpy(), ddof=1)) if table[style].notna().sum() > 1 else 0.0
            for style in table.columns}


def plan(forecast: dict, data: dict, stock: pd.DataFrame, last_day, settings: Settings,
         note: dict | None = None) -> dict:
    """Stock position and alert for every product. `note` (from choose_settings) is added to the settings."""
    spread = daily_spread(data, last_day)
    z, lead, lead_sd = settings.z, settings.lead_time_days, settings.lead_time_sd_days
    by_style = {p["style_code"]: p for p in forecast["products"]}
    rows = []
    for style, variants in stock.groupby("style_code", sort=False):
        product = by_style.get(style)
        if product is None:
            continue
        on_hand = int(variants["on_hand"].sum())
        known = bool(variants["counted"].any())
        if product["next_4_weeks"]:
            daily = product["next_4_weeks"]["forecast"] / 28
            method = "formula"
        else:
            daily = product["average_per_week"] / 7
            method = "minimum"
        sd = spread.get(style, 0.0)
        if method == "formula":
            safety = z * math.sqrt(lead * sd ** 2 + daily ** 2 * lead_sd ** 2)
            reorder_point = math.ceil(daily * lead + safety)
            safety_stock = math.ceil(safety)
        else:
            safety_stock = None
            reorder_point = max(1, math.ceil(MINIMUM_LEAD_TIMES * daily * lead)) if daily > 0 else 0
        cover = on_hand / daily if daily > 0 else None
        out = variants[variants["on_hand"] == 0]
        costs = variants["unit_cost"].fillna(0)
        value = float((variants["on_hand"] * costs).sum())
        average_cost = value / on_hand if on_hand else float(costs.mean() if len(costs) else 0)

        if not known:
            status = "no_stock_data"
        elif on_hand == 0 and daily > 0:
            status = "out_of_stock"
        elif daily > 0 and on_hand <= reorder_point:
            status = "reorder"
        elif on_hand > math.ceil(daily * settings.overstock_days):
            # At least one whole unit beyond overstock_days of demand (all of it if nothing sells).
            status = "overstock"
        else:
            status = "ok"

        order = None
        excess = None
        if status in ("out_of_stock", "reorder"):
            order = max(0, math.ceil(reorder_point + daily * ORDER_COVER_DAYS - on_hand))
        if status == "overstock":
            excess = on_hand - math.ceil(daily * settings.overstock_days)
        rows.append({
            "style_code": style,
            "product_name": product["product_name"],
            "category": product["category"],
            "forecast_status": product["status"],
            "method": method,
            "on_hand": on_hand,
            "daily_demand": round(daily, 3),
            "daily_demand_sd": round(sd, 3),
            "safety_stock": safety_stock,
            "reorder_point": reorder_point,
            "days_of_cover": None if cover is None else round(cover, 1),
            "runs_out_before_restock": cover is not None and cover < lead,
            "status": status,
            "suggested_order": order,
            "excess_units": excess,
            "excess_value": None if excess is None else round(excess * average_cost, 2),
            "stock_value": round(value, 2),
            "variants": len(variants),
            "variants_out": [f"{r.size} {r.colour}".strip() for r in out.itertuples()],
        })

    order_rank = {"out_of_stock": 0, "reorder": 1, "overstock": 2, "ok": 3, "no_stock_data": 4}
    rows.sort(key=lambda r: (order_rank[r["status"]], -(r["daily_demand"]), r["style_code"]))
    updated = stock["updated_at"].dropna()
    summary = {status: {"products": sum(r["status"] == status for r in rows),
                        "stock_value": round(sum(r["stock_value"] for r in rows if r["status"] == status), 2)}
               for status in order_rank}
    summary["overstock"]["excess_value"] = round(sum(r["excess_value"] or 0 for r in rows), 2)
    # A product can have plenty of stock overall while one size or colour has none.
    summary["sizes_out"] = {"products": sum(1 for r in rows if r["variants_out"] and r["status"] != "out_of_stock"
                                            and r["daily_demand"] > 0),
                            "variants": sum(len(r["variants_out"]) for r in rows if r["status"] != "out_of_stock")}
    return {
        "settings": {"lead_time_days": lead, "lead_time_sd_days": lead_sd, "service_level": settings.service_level,
                     "overstock_days": settings.overstock_days, "z": round(z, 3), **(note or {})},
        "stock_updated_at": updated.max().isoformat() if len(updated) else None,
        "demand_from": forecast["last_week_end"],
        "summary": summary,
        "products": rows,
    }
