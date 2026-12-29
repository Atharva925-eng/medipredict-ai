"""Login, current user and own-password change."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.api.auth_deps import get_current_user
from backend.app.core.config import get_settings
from backend.app.core.security import (
    DUMMY_HASH,
    create_access_token,
    ensure_auth_configured,
    hash_password,
    validate_password,
    verify_password,
)
from backend.app.db.session import get_db
from backend.app.models.tables import AuditLog, User
from backend.app.schemas.auth import ChangePassword, LoginRequest, TokenOut, UserOut
from backend.app.services.users import normalize_username

router = APIRouter(prefix="/api/auth", tags=["auth"])

MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15


def _too_many_failures(db: Session, username: str) -> bool:
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=LOCK_MINUTES)
    count = db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(
            AuditLog.action == "login_failed",
            AuditLog.created_at >= since,
            AuditLog.details["username"].astext == username,
        )
    )
    return count >= MAX_FAILED_LOGINS


@router.post("/login", response_model=TokenOut)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ensure_auth_configured()
    username = normalize_username(body.username)[:50]
    ip = request.client.host if request.client else None

    if _too_many_failures(db, username):
        raise HTTPException(429, f"Too many failed attempts. Try again in {LOCK_MINUTES} minutes.")

    user = db.scalar(select(User).where(User.username == username))
    password_ok = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not password_ok or not user.is_active:
        db.add(AuditLog(action="login_failed", entity="user", details={"username": username, "ip": ip}))
        db.commit()
        raise HTTPException(401, "Incorrect username or password.", headers={"WWW-Authenticate": "Bearer"})

    db.add(AuditLog(user_id=user.id, action="login_success", entity="user", entity_id=str(user.id), details={"ip": ip}))
    db.commit()
    return TokenOut(
        access_token=create_access_token(user.id),
        expires_in_minutes=get_settings().access_token_minutes,
        user=UserOut.model_validate(user),
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/change-password", status_code=204)
def change_password(body: ChangePassword, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect.")
    try:
        validate_password(body.new_password, user.username)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if body.new_password == body.current_password:
        raise HTTPException(400, "The new password must differ from the current one.")
    user.password_hash = hash_password(body.new_password)
    db.add(AuditLog(user_id=user.id, action="password_changed", entity="user", entity_id=str(user.id)))
    db.commit()
    return Response(status_code=204)
