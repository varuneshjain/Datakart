"""Stock planning settings: lead time, service level and the overstock limit.

Every member can read them; only owners and admins can save them. The database rules in
migration 0007 enforce this as well, so the check here only gives a clear message.
"""

from dataclasses import asdict
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.auth import CurrentUser
from app.core.database import user_session
from app.ml import inventory

router = APIRouter(prefix="/api/v1", tags=["Stock settings"])

EDITORS = ["owner", "admin"]

SAVE = """
insert into app.stock_settings
    (organization_id, lead_time_days, lead_time_sd_days, service_level, overstock_days)
values (:org, :lead_time_days, :lead_time_sd_days, :service_level, :overstock_days)
on conflict (organization_id) do update set
    lead_time_days = excluded.lead_time_days,
    lead_time_sd_days = excluded.lead_time_sd_days,
    service_level = excluded.service_level,
    overstock_days = excluded.overstock_days,
    updated_by = app.current_user_id(),
    updated_at = now()
"""


class StockSettingsInput(BaseModel):
    # The same limits as the database and the Stock page. One decimal is kept, like the database.
    lead_time_days: Annotated[float, Field(ge=1, le=180)]
    lead_time_sd_days: Annotated[float, Field(ge=0, le=60)]
    service_level: Annotated[float, Field(ge=80, le=99.9)]
    overstock_days: Annotated[int, Field(ge=30, le=365)]


def describe(session, organization_id: UUID) -> dict:
    settings, saved = inventory.saved_settings(session, organization_id)
    can_edit = session.execute(text("select app.has_role(:org, :roles)"),
                               {"org": organization_id, "roles": EDITORS}).scalar_one()
    return {"settings": asdict(settings), "defaults": asdict(inventory.Settings()),
            "saved": saved, "can_edit": bool(can_edit)}


def require_member(session, organization_id: UUID) -> None:
    member = session.execute(text("select app.is_member(:org)"), {"org": organization_id}).scalar_one()
    if not member:
        raise HTTPException(status_code=404, detail="Business not found.")


@router.get("/organizations/{organization_id}/stock-settings")
def get_stock_settings(user: CurrentUser, organization_id: UUID) -> dict:
    """The settings the Stock and Advice pages use, the defaults, and whether you may change them."""
    with user_session(user.id) as session:
        require_member(session, organization_id)
        return describe(session, organization_id)


@router.put("/organizations/{organization_id}/stock-settings")
def save_stock_settings(user: CurrentUser, organization_id: UUID, body: StockSettingsInput) -> dict:
    """Save the business's stock settings (owners and admins)."""
    values = {key: round(value, 1) if isinstance(value, float) else value
              for key, value in body.model_dump().items()}
    with user_session(user.id) as session:
        require_member(session, organization_id)
        allowed = session.execute(text("select app.has_role(:org, :roles)"),
                                  {"org": organization_id, "roles": EDITORS}).scalar_one()
        if not allowed:
            raise HTTPException(status_code=403, detail="Only owners and admins can change stock settings.")
        session.execute(text(SAVE), {"org": organization_id, **values})
        return describe(session, organization_id)
