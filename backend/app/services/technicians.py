from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.security import hash_password
from app.models import Handyman, HandymanStatus, User, UserRole


def provision_technician(db, handyman_id, email, password):
    if len(password.encode()) > 72:
        raise HTTPException(422, "Password exceeds bcrypt byte limit")
    handyman = db.get(Handyman, handyman_id)
    if not handyman or handyman.status != HandymanStatus.active:
        raise HTTPException(409, "Choose an active handyman")
    if db.scalar(
        select(User.id).where(
            (func.lower(User.email) == email.lower()) | (User.handyman_id == handyman.id)
        )
    ):
        raise HTTPException(409, "Email or handyman already has an account")
    user = User(
        email=email.lower(),
        full_name=handyman.full_name,
        password_hash=hash_password(password),
        role=UserRole.technician,
        handyman_id=handyman.id,
        is_active=True,
        must_change_password=False,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Account already exists") from None
    return user
