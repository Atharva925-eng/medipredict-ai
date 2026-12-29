"""Administrator-only endpoints: user management and the audit log."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.api.auth_deps import require_admin
from backend.app.core.security import hash_password, validate_password
from backend.app.db.session import get_db
from backend.app.models.tables import AuditLog, User
from backend.app.schemas.auth import UserCreate, UserOut, UserUpdate
from backend.app.services.users import UserExists, create_user

router = APIRouter(prefix="/api", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.username)).all()


@router.post("/users", response_model=UserOut, status_code=201)
def add_user(body: UserCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        user = create_user(db, body.username, body.full_name, body.role, body.password)
        db.add(
            AuditLog(
                user_id=admin.id, action="user_created", entity="user", entity_id=str(user.id),
                details={"username": user.username, "role": user.role},
            )
        )
        db.commit()
    except (UserExists, IntegrityError):
        db.rollback()
        raise HTTPException(409, "That username is already taken.")
    db.refresh(user)
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(404, "User not found.")
    changes = body.model_dump(exclude_unset=True)
    if target.id == admin.id and (
        changes.get("is_active") is False or changes.get("role", "administrator") != "administrator"
    ):
        raise HTTPException(400, "You cannot deactivate or demote your own account.")

    new_password = changes.pop("new_password", None)
    if new_password is not None:
        try:
            validate_password(new_password, target.username)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        target.password_hash = hash_password(new_password)
    for key, value in changes.items():
        setattr(target, key, value)

    db.add(
        AuditLog(
            user_id=admin.id, action="user_updated", entity="user", entity_id=str(target.id),
            details={"username": target.username, "changes": changes, "password_reset": new_password is not None},
        )
    )
    db.commit()
    db.refresh(target)
    return target


@router.get("/audit-logs")
def audit_logs(
    action: str | None = Query(None, max_length=60),
    user_id: int | None = None,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    stmt = (
        select(AuditLog, User.username)
        .select_from(AuditLog)
        .outerjoin(User, User.id == AuditLog.user_id)
        .order_by(AuditLog.id.desc())
        .limit(limit)
    )
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)
    return [
        {
            "id": a.id, "created_at": a.created_at, "user_id": a.user_id, "username": uname,
            "action": a.action, "entity": a.entity, "entity_id": a.entity_id, "details": a.details,
        }
        for a, uname in db.execute(stmt).all()
    ]
