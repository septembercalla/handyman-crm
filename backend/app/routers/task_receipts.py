"""Private receipts and an explicit add-later decision, on the shared CRM database."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.config import settings
from app.core.deps import CurrentUser, DbSession
from app.models import MaterialsPaidBy, TaskReceipt, TaskStatus, UserRole
from app.routers.lead_attachments import _cleanup, _storage, _validate
from app.routers.mobile import Principal, authorized_task, task_out
from app.services.storage import StorageError, iter_file
from app.services.tasks import get_task_or_404


def enabled():
    if not settings.MATERIAL_RECEIPTS_ENABLED:
        raise HTTPException(503, "Receipt feature is not enabled yet")


router = APIRouter(tags=["material receipts"], dependencies=[Depends(enabled)])


def receipt_out(row):
    return {
        "id": str(row.id),
        "decision": row.decision,
        "materials_cost": str(row.materials_cost),
        "created_at": row.created_at,
        "actor_name": row.actor_name,
        "file_name": row.file_name,
        "size_bytes": row.size_bytes,
    }


def listing(db, task):
    rows = db.scalars(
        select(TaskReceipt)
        .where(TaskReceipt.task_id == task.id)
        .order_by(TaskReceipt.created_at, TaskReceipt.id)
    ).all()
    return {
        "status": (rows[-1].decision if rows else "missing")
        if task.materials_cost > 0
        else "not_required",
        "items": [receipt_out(row) for row in rows],
    }


@router.get("/tasks/{task_id}/receipts")
def web_list(task_id: uuid.UUID, db: DbSession, _: CurrentUser):
    return listing(db, get_task_or_404(db, task_id))


@router.get("/mobile/tasks/{task_id}/receipts")
def mobile_list(task_id: uuid.UUID, principal: Principal, db: DbSession):
    return listing(db, authorized_task(db, task_id, principal[0]))


def save(db, task, user, decision, file, *, materials, payer=None, labor=None, reason=""):
    # Validate and store the object before changing financial values. Commit metadata and
    # costs together. A failed DB transaction cleans up the private object.
    if materials > 0 and decision not in {"attached", "deferred"}:
        raise HTTPException(422, "Attach a receipt or explicitly choose add later")
    if decision == "attached" and file is None:
        raise HTTPException(422, "Receipt photo required")
    if file is not None and decision != "attached":
        raise HTTPException(422, "Choose attach for a receipt photo")
    key = None
    storage = None
    metadata = {}
    if file is not None:
        name, extension, mime, size = _validate(file)
        storage = _storage()
        key = f"task-receipts/{task.id}/{uuid.uuid4()}{extension}"
        try:
            storage.put(key, file.file)
        except (StorageError, OSError) as exc:
            _cleanup(storage, key)
            raise HTTPException(503, "Receipt upload failed; costs were not saved") from exc
        metadata = {"file_name": name, "storage_key": key, "mime_type": mime, "size_bytes": size}
    try:
        now = datetime.now(UTC)
        if payer is not None:
            previous = f"labor={task.labor_price}, materials={task.materials_cost}"
            task.materials_cost = materials
            task.materials_paid_by = payer
            if labor is not None:
                task.labor_price = labor
                task.internal_notes = (task.internal_notes or "") + (
                    f"\n[Mobile costs {now.isoformat()} by {user.id}; previous {previous}; "
                    f"new labor={labor}, materials={materials}] {reason.strip()}"
                )
        # Also advance the existing optimistic revision for late receipt changes.
        task.updated_at = now
        if materials > 0 or file is not None:
            db.add(
                TaskReceipt(
                    task_id=task.id,
                    decision=decision,
                    materials_cost=materials,
                    created_at=now,
                    actor_id=user.id,
                    actor_name=user.full_name,
                    **metadata,
                )
            )
        db.flush()
        result = {"task": task_out(task, user), "receipts": listing(db, task)}
        db.commit()
        return result
    except Exception:
        db.rollback()
        if key and storage:
            _cleanup(storage, key)
        raise


@router.post("/mobile/tasks/{task_id}/costs-with-receipt")
def costs_with_receipt(
    task_id: uuid.UUID,
    principal: Principal,
    db: DbSession,
    expected_revision: Annotated[int, Form(ge=1)],
    materials_cost: Annotated[Decimal, Form(ge=0, le=1000000, decimal_places=2)],
    materials_paid_by: Annotated[MaterialsPaidBy, Form()],
    decision: Annotated[Literal["attached", "deferred", "not_required"], Form()],
    labor_price: Annotated[Decimal | None, Form(gt=0, le=1000000, decimal_places=2)] = None,
    reason: Annotated[str, Form(max_length=2000)] = "",
    file: Annotated[UploadFile | None, File()] = None,
):
    user = principal[0]
    task = authorized_task(db, task_id, user)
    if user.role != UserRole.technician:
        raise HTTPException(403, "Technician action required")
    if task.status not in {TaskStatus.assigned, TaskStatus.in_progress}:
        raise HTTPException(409, "Costs are locked after job closure")
    if task.revision != expected_revision:
        raise HTTPException(409, "Task changed; refresh and retry")
    if labor_price is not None and len(reason.strip()) < 5:
        raise HTTPException(422, "Explain the agreed price change")
    return save(
        db,
        task,
        user,
        decision,
        file,
        materials=materials_cost,
        payer=materials_paid_by,
        labor=labor_price,
        reason=reason,
    )


@router.post("/mobile/tasks/{task_id}/receipts")
def late_receipt(
    task_id: uuid.UUID,
    principal: Principal,
    db: DbSession,
    expected_revision: Annotated[int, Form(ge=1)],
    file: Annotated[UploadFile, File()],
):
    user = principal[0]
    task = authorized_task(db, task_id, user)
    if user.role != UserRole.technician:
        raise HTTPException(403, "Technician action required")
    if task.status == TaskStatus.cancelled:
        raise HTTPException(409, "Cancelled job")
    if task.revision != expected_revision:
        raise HTTPException(409, "Task changed; refresh and retry")
    return save(db, task, user, "attached", file, materials=task.materials_cost)


@router.get("/tasks/{task_id}/receipts/{receipt_id}/content")
def web_content(task_id: uuid.UUID, receipt_id: uuid.UUID, db: DbSession, _: CurrentUser):
    get_task_or_404(db, task_id)
    row = db.scalar(
        select(TaskReceipt).where(TaskReceipt.task_id == task_id, TaskReceipt.id == receipt_id)
    )
    if row is None or row.decision != "attached":
        raise HTTPException(404, "Receipt not found")
    try:
        source = _storage().open(row.storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Receipt file not found") from exc
    return StreamingResponse(
        iter_file(source),
        media_type=row.mime_type,
        headers={
            "Content-Disposition": "inline; filename*=UTF-8''" + quote(row.file_name, safe=""),
            "Content-Length": str(row.size_bytes),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
