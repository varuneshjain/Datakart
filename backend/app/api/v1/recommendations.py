"""Recommendations and the decisions people make about them.

Recommendations are worked out on each request from the stock plan, the forecasts, the
pricing report and the churn report. Accepting one only records the decision: nothing is
ever carried out automatically.
"""

from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import text

from app.analytics.pricing import pricing_report
from app.api.v1.analytics import churn_report, forecast_report, product_forecast_report, run_report
from app.core.auth import CurrentUser
from app.core.database import user_session
from app.ml import inventory, product_forecast
from app.recommendations import engine

router = APIRouter(prefix="/api/v1", tags=["Recommendations"])

DECIDERS = ["owner", "admin", "analyst"]
HISTORY_ROWS = 200

Kind = Literal["produce_more", "produce_less", "restock", "price_review", "category_demand", "retention",
               "poor_profitability"]

DECISIONS = """
select d.recommendation_key, d.kind, d.title, d.decision, d.note, d.decided_at,
       coalesce(p.full_name, 'A former member') as decided_by
from app.recommendation_decisions d
left join app.profiles p on p.id = d.decided_by
where d.organization_id = :org
order by d.decided_at desc
limit :limit
"""


def recommendation_report(session, organization_id: UUID, filters, last_day) -> dict:
    """Everything the Advice page shows. `filters` must cover the last 90 days."""
    if last_day is None:
        return {"recommendations": None}
    data = product_forecast.load(session, organization_id)
    products = product_forecast_report(session, organization_id, data)["forecast"]
    if products is None:
        return {"recommendations": None}
    settings, note = inventory.choose_settings(session, organization_id)
    stock = inventory.plan(products, data, inventory.load_stock(session, organization_id), last_day,
                           settings, note)
    pricing = pricing_report(session, filters, last_day)
    demand = forecast_report(session, organization_id, None, "units")["forecast"]
    churn = churn_report(session, organization_id, None)
    built = engine.build(stock, products, pricing, demand, churn)
    rows = [dict(r) for r in session.execute(
        text(DECISIONS), {"org": organization_id, "limit": HISTORY_ROWS}).mappings()]
    arranged = engine.arrange(built, rows, datetime.now(timezone.utc))
    can_decide = session.execute(text("select app.has_role(:org, :roles)"),
                                 {"org": organization_id, "roles": DECIDERS}).scalar_one()
    history = [{**r, "decided_at": r["decided_at"].isoformat()} for r in rows]
    return {"recommendations": {**arranged, "history": history, "can_decide": bool(can_decide),
                                "snooze_days": engine.SNOOZE_DAYS, "max_per_kind": engine.MAX_PER_KIND,
                                "lead_time_days": stock["settings"]["lead_time_days"],
                                "stock_settings": stock["settings"]}}


@router.get("/recommendations")
def recommendations(user: CurrentUser, organization_id: UUID) -> dict:
    """Open recommendations, advice held back by conflicts, and the history of decisions.

    Product and stock advice uses the last 90 days and the business's saved stock settings
    (default lead time 14 ± 4 days).
    """
    return run_report(user, organization_id, None, None, None, "90d",
                      lambda session, filters, last_day: recommendation_report(session, organization_id, filters,
                                                                               last_day))


class DecisionIn(BaseModel):
    organization_id: UUID
    recommendation_key: Annotated[str, StringConstraints(min_length=3, max_length=200)]
    kind: Kind
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    decision: Literal["accepted", "dismissed", "reopened"]
    note: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=1000)] = Field(default=None)

    @model_validator(mode="after")
    def key_matches_kind(self) -> "DecisionIn":
        if not self.recommendation_key.startswith(f"{self.kind}:") or len(self.recommendation_key) == len(self.kind) + 1:
            raise ValueError("The recommendation key must be the kind, a colon and the subject.")
        if self.note == "":
            self.note = None
        return self


@router.post("/recommendations/decisions", status_code=201)
def decide(user: CurrentUser, body: DecisionIn) -> dict:
    """Record that someone accepted, dismissed or reopened a recommendation. Nothing is carried out."""
    with user_session(user.id) as session:
        member = session.execute(text("select app.is_member(:org)"), {"org": body.organization_id}).scalar_one()
        if not member:
            raise HTTPException(status_code=404, detail="Business not found.")
        allowed = session.execute(text("select app.has_role(:org, :roles)"),
                                  {"org": body.organization_id, "roles": DECIDERS}).scalar_one()
        if not allowed:
            raise HTTPException(status_code=403, detail="Viewers can see recommendations but cannot decide on them.")
        row = session.execute(
            text("insert into app.recommendation_decisions "
                 "(organization_id, recommendation_key, kind, title, decision, note) "
                 "values (:org, :key, :kind, :title, :decision, :note) "
                 "returning recommendation_key, decision, note, decided_at"),
            {"org": body.organization_id, "key": body.recommendation_key, "kind": body.kind,
             "title": body.title, "decision": body.decision, "note": body.note},
        ).mappings().one()
        # The session commits when this block ends.
    return {**row, "decided_at": row["decided_at"].isoformat()}
