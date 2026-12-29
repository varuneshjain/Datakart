"""The truth about each marketplace: no live connection, where the data came from, and what
access the marketplace offers. Nothing here simulates a connection."""

from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from app.core.auth import CurrentUser
from app.core.database import user_session
from app.marketplaces.access import ACCESS, CHECKED

router = APIRouter(prefix="/api/v1", tags=["Marketplaces"])

STATUS = """
select m.id, m.name, m.sort_order,
       c.status, c.business_model,
       count(o.id) filter (where o.data_source = 'synthetic') as demo_orders,
       count(o.id) filter (where o.data_source = 'csv_import') as imported_orders,
       max((o.ordered_at at time zone 'Asia/Kolkata')::date) as last_order_day,
       max(b.completed_at) as last_import_at
from app.marketplaces m
left join app.marketplace_connections c on c.organization_id = :org and c.marketplace_id = m.id
left join app.orders o on o.organization_id = :org and o.marketplace_id = m.id
left join app.import_batches b on b.organization_id = :org and b.id = o.import_batch_id
    and b.source = 'csv_import' and b.status = 'completed'
group by m.id, m.name, m.sort_order, c.status, c.business_model
order by m.sort_order
"""


@router.get("/marketplaces")
def marketplaces(user: CurrentUser, organization_id: UUID) -> dict:
    """Each marketplace's connection status, the data DataKart holds for it, and its API access."""
    with user_session(user.id) as session:
        member = session.execute(text("select app.is_member(:org)"), {"org": organization_id}).scalar_one()
        if not member:
            raise HTTPException(status_code=404, detail="Business not found.")
        rows = session.execute(text(STATUS), {"org": organization_id}).mappings().all()

    out = []
    for row in rows:
        access = ACCESS[row["id"]]
        demo, imported = int(row["demo_orders"]), int(row["imported_orders"])
        out.append({
            "id": row["id"],
            "name": row["name"],
            "business_model": row["business_model"],
            # There is no live connection code at all, so the live status can only be "not connected".
            "live_connection": "not_connected",
            "data_source": "csv_import" if imported else ("demo" if demo else "none"),
            "demo_orders": demo,
            "imported_orders": imported,
            "last_order_day": row["last_order_day"].isoformat() if row["last_order_day"] else None,
            "last_import_at": row["last_import_at"].isoformat() if row["last_import_at"] else None,
            "access": {
                "gate": access["gate"],
                "summary": access["summary"],
                "needs": access["needs"],
                "official_source": access["official"],
                "sources": [{"title": title, "url": url} for title, url in access["sources"]],
            },
        })
    return {"checked": CHECKED, "marketplaces": out}
