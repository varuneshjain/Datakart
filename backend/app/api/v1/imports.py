from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy import text

from app.api.v1.analytics import warm_up
from app.core.auth import CurrentUser
from app.core.database import user_session
from app.importers.files import MAX_BYTES, FileProblem
from app.importers.save import save_orders, save_products
from app.importers.templates import check_rows

router = APIRouter(prefix="/api/v1", tags=["Imports"])

Template = Literal["products", "orders"]
SHOWN_ERRORS = 200


class RowProblem(BaseModel):
    row: int
    column: str | None
    message: str


class ImportResult(BaseModel):
    batch_id: UUID | None
    saved: bool
    rows_read: int
    rows_ready: int
    rows_saved: int
    rows_already_saved: int
    error_count: int
    errors: list[RowProblem]
    ignored_columns: list[str]
    removed_personal_columns: list[str]


class ImportSummary(BaseModel):
    id: UUID
    file_name: str | None
    status: str
    rows_read: int
    rows_saved: int
    error_count: int
    created_at: str


def check_can_import(session, organization_id: UUID) -> None:
    allowed = session.execute(
        text("select app.has_role(:org, array['owner', 'admin'])"), {"org": organization_id}
    ).scalar_one()
    if not allowed:
        raise HTTPException(status_code=403, detail="Only owners and admins can import data.")
    demo = session.execute(
        text("select exists (select 1 from app.products where organization_id = :org and data_source = 'synthetic')"),
        {"org": organization_id},
    ).scalar_one()
    if demo:
        raise HTTPException(
            status_code=409,
            detail="This business has demo data. Import real data into a separate business, "
            "so demo and real numbers never mix.",
        )


@router.post("/imports")
async def import_file(
    user: CurrentUser,
    background: BackgroundTasks,
    organization_id: Annotated[UUID, Form()],
    template: Annotated[Template, Form()],
    file: Annotated[UploadFile, File()],
    preview: Annotated[bool, Form()] = False,
) -> ImportResult:
    """Check a CSV or Excel file and, unless this is a preview, save its good rows."""
    content = await file.read(MAX_BYTES + 1)
    file_name = (file.filename or "upload")[-255:]
    try:
        checked = check_rows(template, file_name, content)
    except FileProblem as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    with user_session(user.id) as session:
        check_can_import(session, organization_id)
        # Everything below is undone for a preview, or if anything fails.
        attempt = session.begin_nested()
        batch_id = session.execute(
            text(
                "insert into app.import_batches (organization_id, source, file_name, created_by) "
                "values (:org, 'csv_import', :name, :user) returning id"
            ),
            {"org": organization_id, "name": file_name, "user": user.id},
        ).scalar_one()
        save = save_products if template == "products" else save_orders
        rows_saved = save(session, organization_id, batch_id, checked)
        problem_rows = {e.row for e in checked.errors}
        rows_ready = sum(1 for r in checked.rows if r["_row"] not in problem_rows)
        if checked.errors:
            session.execute(
                text(
                    "insert into app.import_errors (organization_id, import_batch_id, row_number, column_name, message) "
                    "values (:org, :batch, :row, :column, :message)"
                ),
                [{"org": organization_id, "batch": batch_id, "row": e.row, "column": e.column,
                  "message": e.message} for e in checked.errors],
            )
        session.execute(
            text(
                "update app.import_batches set status = :status, rows_read = :read, rows_saved = :saved, "
                "completed_at = now() where id = :batch"
            ),
            {"status": "completed" if rows_ready else "failed",
             "read": checked.rows_read, "saved": rows_saved, "batch": batch_id},
        )
        if preview:
            attempt.rollback()
        else:
            attempt.commit()

    if not preview and rows_saved:
        # New data: train the slow models now, after this answer is sent.
        background.add_task(warm_up, user.id, organization_id)

    checked.errors.sort(key=lambda e: e.row)
    return ImportResult(
        batch_id=None if preview else batch_id,
        saved=not preview,
        rows_read=checked.rows_read,
        rows_ready=rows_ready,
        rows_saved=0 if preview else rows_saved,
        rows_already_saved=rows_ready - rows_saved,
        error_count=len(checked.errors),
        errors=[RowProblem(row=e.row, column=e.column, message=e.message) for e in checked.errors[:SHOWN_ERRORS]],
        ignored_columns=checked.ignored_columns,
        removed_personal_columns=checked.removed_personal_columns,
    )


@router.get("/imports")
def list_imports(user: CurrentUser, organization_id: Annotated[UUID, Query()]) -> list[ImportSummary]:
    """The organization's uploads, newest first."""
    with user_session(user.id) as session:
        rows = session.execute(
            text(
                "select b.id, b.file_name, b.status, b.rows_read, b.rows_saved, b.created_at, "
                "(select count(*) from app.import_errors e where e.import_batch_id = b.id) as error_count "
                "from app.import_batches b where b.organization_id = :org and b.source = 'csv_import' "
                "order by b.created_at desc limit 100"
            ),
            {"org": organization_id},
        ).mappings()
        return [ImportSummary(**{**row, "created_at": row["created_at"].isoformat()}) for row in rows]


@router.get("/imports/{batch_id}/errors")
def import_errors(user: CurrentUser, batch_id: UUID) -> list[RowProblem]:
    """Every problem found in one upload."""
    with user_session(user.id) as session:
        found = session.execute(
            text("select 1 from app.import_batches where id = :id"), {"id": batch_id}
        ).first()
        if not found:
            raise HTTPException(status_code=404, detail="That upload was not found.")
        rows = session.execute(
            text(
                "select row_number as row, column_name as column, message from app.import_errors "
                "where import_batch_id = :id order by row_number, id"
            ),
            {"id": batch_id},
        ).mappings()
        return [RowProblem(**row) for row in rows]
