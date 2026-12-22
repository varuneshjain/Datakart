from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.auth import CurrentUser, not_signed_in
from app.core.database import user_session

router = APIRouter(prefix="/api/v1", tags=["Accounts"])

# No control characters, and the same length limits as the database.
NO_CONTROL_CHARACTERS = r"^[^\x00-\x1f\x7f]+$"
PersonName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=100,
        pattern=NO_CONTROL_CHARACTERS,
    ),
]
OrganizationName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=2,
        max_length=100,
        pattern=NO_CONTROL_CHARACTERS,
    ),
]


class Organization(BaseModel):
    id: UUID
    name: str
    role: Literal["owner", "admin", "analyst", "viewer"]


class Me(BaseModel):
    id: UUID
    email: str | None
    full_name: str | None
    organizations: list[Organization]


class ProfileInput(BaseModel):
    full_name: PersonName


class OrganizationInput(BaseModel):
    name: OrganizationName


@router.get("/me")
def read_me(user: CurrentUser) -> Me:
    """Return the signed-in user and their organizations."""
    with user_session(user.id) as session:
        full_name = session.execute(
            text("select full_name from app.profiles where id = :id"),
            {"id": user.id},
        ).scalar_one_or_none()
        rows = session.execute(
            text(
                """
                select o.id, o.name, m.role
                from app.organization_members as m
                join app.organizations as o on o.id = m.organization_id
                where m.user_id = :id
                order by o.name, o.id
                """
            ),
            {"id": user.id},
        ).mappings()
        organizations = [Organization(**row) for row in rows]
    return Me(
        id=user.id,
        email=user.email,
        full_name=full_name,
        organizations=organizations,
    )


@router.put("/me", status_code=204)
def save_me(user: CurrentUser, data: ProfileInput) -> None:
    """Save the signed-in user's name."""
    try:
        with user_session(user.id) as session:
            session.execute(
                text(
                    """
                    insert into app.profiles (id, full_name)
                    values (:id, :full_name)
                    on conflict (id) do update set full_name = excluded.full_name
                    """
                ),
                {"id": user.id, "full_name": data.full_name},
            )
    except IntegrityError as error:
        # The account was deleted after this login token was issued.
        raise not_signed_in() from error


@router.post("/organizations", status_code=201)
def create_organization(user: CurrentUser, data: OrganizationInput) -> Organization:
    """Create an organization. The signed-in user becomes its owner."""
    with user_session(user.id) as session:
        has_profile = session.execute(
            text("select exists (select 1 from app.profiles where id = :id)"),
            {"id": user.id},
        ).scalar_one()
        if not has_profile:
            raise HTTPException(
                status_code=409,
                detail="Add your name before creating an organization.",
            )
        organization_id = session.execute(
            text("select app.create_organization(:name)"), {"name": data.name}
        ).scalar_one()
    return Organization(id=organization_id, name=data.name, role="owner")
