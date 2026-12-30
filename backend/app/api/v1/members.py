"""Business settings: its name and its members.

The rules (who may add, change or remove whom) live in the database functions of migration
0006, so they hold however the database is reached. This module only turns their refusals
into clear answers.
"""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.api.v1.accounts import OrganizationName
from app.core.auth import CurrentUser
from app.core.database import user_session

router = APIRouter(prefix="/api/v1", tags=["Members"])

Role = Literal["owner", "admin", "analyst", "viewer"]
# A light check; the database decides whether an account with this email exists.
Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]

# Postgres error codes raised on purpose by the functions in migration 0006.
STATUS_FOR = {
    "42501": 403,  # insufficient_privilege: the caller's role does not allow it
    "P0002": 404,  # no_data_found: no such member, organization or account
    "23514": 400,  # check_violation: the last owner
    "23505": 409,  # unique_violation: already a member
    "22023": 400,  # invalid_parameter_value: unknown role
}


def refused(error: DBAPIError) -> HTTPException:
    code = getattr(error.orig, "sqlstate", None)
    if code not in STATUS_FOR:
        raise error
    if code == "23505":
        message = "That person is already a member of this business."
    else:
        message = error.orig.diag.message_primary or "Not allowed."
    return HTTPException(status_code=STATUS_FOR[code], detail=message)


class NameInput(BaseModel):
    name: OrganizationName


class AddInput(BaseModel):
    email: Email
    role: Role


class RoleInput(BaseModel):
    role: Role


def members_of(session, organization_id: UUID) -> list[dict]:
    rows = session.execute(text("select * from app.organization_member_list(:org)"),
                           {"org": organization_id}).mappings().all()
    return [{**row, "joined_at": row["joined_at"].isoformat()} for row in rows]


@router.get("/organizations/{organization_id}/members")
def list_members(user: CurrentUser, organization_id: UUID) -> dict:
    """The business's members with their roles, and what the signed-in user may change."""
    with user_session(user.id) as session:
        try:
            members = members_of(session, organization_id)
        except DBAPIError as error:
            raise refused(error) from error
        name = session.execute(text("select name from app.organizations where id = :org"),
                               {"org": organization_id}).scalar_one()
    mine = next(m["role"] for m in members if m["user_id"] == user.id)
    return {"organization": {"id": organization_id, "name": name}, "my_role": mine, "me": user.id,
            "can_manage": mine in ("owner", "admin"), "can_rename": mine in ("owner", "admin"),
            "members": members}


@router.patch("/organizations/{organization_id}", status_code=204)
def rename(user: CurrentUser, organization_id: UUID, data: NameInput) -> None:
    """Rename the business. Owners and admins only."""
    with user_session(user.id) as session:
        if not session.execute(text("select app.is_member(:org)"), {"org": organization_id}).scalar_one():
            raise HTTPException(status_code=404, detail="Business not found.")
        changed = session.execute(text("update app.organizations set name = :name where id = :org"),
                                  {"name": data.name, "org": organization_id}).rowcount
        if not changed:
            raise HTTPException(status_code=403, detail="Only owners and admins can rename the business.")


@router.post("/organizations/{organization_id}/members", status_code=201)
def add(user: CurrentUser, organization_id: UUID, data: AddInput) -> dict:
    """Add someone who already has a DataKart account, by their email."""
    with user_session(user.id) as session:
        try:
            session.execute(text("select app.add_member(:org, :email, :role)"),
                            {"org": organization_id, "email": data.email, "role": data.role})
        except DBAPIError as error:
            raise refused(error) from error
        return {"members": members_of(session, organization_id)}


@router.patch("/organizations/{organization_id}/members/{member_id}")
def change_role(user: CurrentUser, organization_id: UUID, member_id: UUID, data: RoleInput) -> dict:
    with user_session(user.id) as session:
        try:
            session.execute(text("select app.change_member_role(:org, :member, :role)"),
                            {"org": organization_id, "member": member_id, "role": data.role})
        except DBAPIError as error:
            raise refused(error) from error
        return {"members": members_of(session, organization_id)}


@router.delete("/organizations/{organization_id}/members/{member_id}", status_code=204)
def remove(user: CurrentUser, organization_id: UUID, member_id: UUID) -> None:
    """Remove a member, or leave the business when `member_id` is yourself."""
    with user_session(user.id) as session:
        try:
            session.execute(text("select app.remove_member(:org, :member)"),
                            {"org": organization_id, "member": member_id})
        except DBAPIError as error:
            raise refused(error) from error
