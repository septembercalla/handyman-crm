import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select

from app.core.deps import AdminUser, CurrentUser, DbSession
from app.models import Handyman, HandymanDocument, HandymanStatus, Task, User, UserRole
from app.schemas import HandymanCreate, HandymanOut, HandymanUpdate, TaskOut
from app.services.geocoding import geocode
from app.services.storage import get_private_storage

router = APIRouter(prefix="/handymen", tags=["handymen"])

ADDRESS_FIELDS = {"street_address", "city", "state", "zip"}


def _get_or_404(db, handyman_id: uuid.UUID) -> Handyman:
    handyman = db.get(Handyman, handyman_id)
    if not handyman:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handyman not found")
    return handyman


def _refresh_coordinates(handyman: Handyman) -> None:
    handyman.latitude = None
    handyman.longitude = None
    coords = geocode(
        handyman.street_address,
        handyman.city,
        handyman.state,
        handyman.zip,
    )
    if coords:
        handyman.latitude, handyman.longitude = coords


@router.get("", response_model=list[HandymanOut])
def list_handymen(
    db: DbSession,
    _: CurrentUser,
    status_filter: Annotated[HandymanStatus | None, Query(alias="status")] = None,
    search: str | None = None,
) -> list[Handyman]:
    stmt = select(Handyman)
    if status_filter is not None:
        stmt = stmt.where(Handyman.status == status_filter)
    if search:
        needle = f"%{search.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Handyman.full_name).like(needle),
                func.lower(Handyman.email).like(needle),
                func.lower(Handyman.phone).like(needle),
            )
        )
    stmt = stmt.order_by(Handyman.full_name)
    return list(db.execute(stmt).scalars().all())


@router.post("", response_model=HandymanOut, status_code=status.HTTP_201_CREATED)
def create_handyman(payload: HandymanCreate, db: DbSession, user: CurrentUser) -> Handyman:
    if "default_payout_percent" in payload.model_fields_set and user.role is not UserRole.admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required to set payout percentage",
        )
    handyman = Handyman(**payload.model_dump())
    _refresh_coordinates(handyman)
    db.add(handyman)
    db.commit()
    db.refresh(handyman)
    return handyman


@router.get("/{handyman_id}", response_model=HandymanOut)
def get_handyman(handyman_id: uuid.UUID, db: DbSession, _: CurrentUser) -> Handyman:
    return _get_or_404(db, handyman_id)


@router.patch("/{handyman_id}", response_model=HandymanOut)
def update_handyman(
    handyman_id: uuid.UUID, payload: HandymanUpdate, db: DbSession, user: CurrentUser
) -> Handyman:
    handyman = _get_or_404(db, handyman_id)
    data = payload.model_dump(exclude_unset=True)
    if "default_payout_percent" in data and user.role is not UserRole.admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required to change payout percentage",
        )
    address_changed = bool(ADDRESS_FIELDS.intersection(data))
    for key, value in data.items():
        setattr(handyman, key, value)
    if address_changed:
        _refresh_coordinates(handyman)
    db.commit()
    db.refresh(handyman)
    return handyman


@router.delete("/{handyman_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_handyman(
    handyman_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
) -> None:
    handyman = _get_or_404(db, handyman_id)
    task_count = db.scalar(
        select(func.count()).select_from(Task).where(Task.handyman_id == handyman_id)
    )
    if task_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This handyman has task history and cannot be permanently deleted. "
                "Set the profile to inactive instead."
            ),
        )

    if db.scalar(select(User.id).where(User.handyman_id == handyman_id).limit(1)):
        raise HTTPException(
            409, "This handyman has a mobile account; deactivate the profile instead"
        )

    documents = list(
        db.execute(select(HandymanDocument).where(HandymanDocument.handyman_id == handyman_id))
        .scalars()
        .all()
    )
    if documents:
        if user.role is not UserRole.admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator access required to delete a profile with documents",
            )
        try:
            storage = get_private_storage()
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Private document storage is not configured",
            ) from exc
        for document in documents:
            storage.delete(document.storage_key)
    db.delete(handyman)
    db.commit()


@router.get("/{handyman_id}/tasks", response_model=list[TaskOut])
def handyman_tasks(
    handyman_id: uuid.UUID,
    db: DbSession,
    _: CurrentUser,
    day: Annotated[date | None, Query(alias="date")] = None,
) -> list[Task]:
    """
    GET /handymen/{id}/tasks?date=YYYY-MM-DD — the day's stops, ordered by time.
    Without `date` it returns every task of that handyman, newest schedule first.
    """
    _get_or_404(db, handyman_id)
    stmt = select(Task).where(Task.handyman_id == handyman_id)
    if day is not None:
        stmt = stmt.where(Task.scheduled_date == day).order_by(
            Task.time_window_start.asc().nulls_last(), Task.task_number
        )
    else:
        stmt = stmt.order_by(Task.scheduled_date.desc().nulls_last(), Task.task_number)
    return list(db.execute(stmt).unique().scalars().all())


class TechnicianAccountInput(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=72)


@router.get("/{handyman_id}/account")
def technician_account(handyman_id: uuid.UUID, db: DbSession, _: AdminUser):
    _get_or_404(db, handyman_id)
    account = db.scalar(
        select(User).where(User.handyman_id == handyman_id, User.role == UserRole.technician)
    )
    return {
        "has_account": account is not None,
        "email": account.email if account else None,
        "is_active": account.is_active if account else None,
    }


@router.post("/{handyman_id}/account", status_code=201)
def create_technician_account(
    handyman_id: uuid.UUID, payload: TechnicianAccountInput, db: DbSession, _: AdminUser
):
    from app.services.technicians import provision_technician

    account = provision_technician(db, handyman_id, str(payload.email), payload.password)
    return {"has_account": True, "email": account.email, "is_active": account.is_active}
