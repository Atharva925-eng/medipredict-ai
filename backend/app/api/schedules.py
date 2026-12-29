"""Maintenance scheduling (feature 4): inspection date and status for an asset or alert."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.auth_deps import get_current_user
from backend.app.api.deps import get_asset_or_404
from backend.app.db.session import get_db
from backend.app.models.tables import Alert, Asset, AuditLog, MaintenanceSchedule, User
from backend.app.schemas.schedules import ScheduleCreate, ScheduleOut, ScheduleStatus, ScheduleUpdate

router = APIRouter(prefix="/api/schedules", tags=["schedules"])


def _out(s: MaintenanceSchedule, asset: Asset) -> ScheduleOut:
    return ScheduleOut(
        id=s.id, asset_code=asset.asset_code, asset_name=asset.asset_name, alert_id=s.alert_id,
        inspection_date=s.inspection_date, status=s.status, assigned_to=s.assigned_to,
        notes=s.notes, created_at=s.created_at, updated_at=s.updated_at,
    )


def _audit(db: Session, user: User, action: str, s: MaintenanceSchedule, details: dict) -> None:
    db.add(
        AuditLog(
            user_id=user.id, action=action, entity="maintenance_schedule",
            entity_id=str(s.id), details=details,
        )
    )


def _open_schedule_id(db: Session, asset_id: int, exclude_id: int | None = None):
    stmt = select(MaintenanceSchedule.id).where(
        MaintenanceSchedule.asset_id == asset_id, MaintenanceSchedule.status == "Scheduled"
    )
    if exclude_id is not None:
        stmt = stmt.where(MaintenanceSchedule.id != exclude_id)
    return db.scalar(stmt)


@router.post("", response_model=ScheduleOut, status_code=201)
def create_schedule(body: ScheduleCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    asset = get_asset_or_404(db, body.asset_code)
    if body.alert_id is not None:
        alert = db.get(Alert, body.alert_id)
        if alert is None or alert.asset_id != asset.id:
            raise HTTPException(400, "alert_id does not exist or belongs to a different asset.")
    open_id = _open_schedule_id(db, asset.id)
    if open_id:
        raise HTTPException(409, f"{asset.asset_code} already has a Scheduled inspection (#{open_id}). Update it instead.")

    s = MaintenanceSchedule(
        alert_id=body.alert_id, asset_id=asset.id, inspection_date=body.inspection_date,
        status="Scheduled", assigned_to=body.assigned_to, notes=body.notes, created_by=user.id,
    )
    db.add(s)
    db.flush()
    _audit(
        db, user, "schedule_created", s,
        {"asset": asset.asset_code, "inspection_date": body.inspection_date.isoformat(), "alert_id": body.alert_id},
    )
    db.commit()
    db.refresh(s)
    return _out(s, asset)


@router.get("", response_model=list[ScheduleOut])
def list_schedules(
    status: ScheduleStatus | None = None,
    asset_code: str | None = None,
    db: Session = Depends(get_db),
):
    stmt = (
        select(MaintenanceSchedule, Asset)
        .select_from(MaintenanceSchedule)
        .join(Asset, Asset.id == MaintenanceSchedule.asset_id)
        .order_by(MaintenanceSchedule.inspection_date, MaintenanceSchedule.id)
    )
    if status:
        stmt = stmt.where(MaintenanceSchedule.status == status)
    if asset_code:
        stmt = stmt.where(Asset.asset_code == asset_code)
    return [_out(s, a) for s, a in db.execute(stmt).all()]


@router.get("/{schedule_id}", response_model=ScheduleOut)
def get_schedule(schedule_id: int, db: Session = Depends(get_db)):
    s = db.get(MaintenanceSchedule, schedule_id)
    if s is None:
        raise HTTPException(404, "Schedule not found.")
    return _out(s, db.get(Asset, s.asset_id))


@router.patch("/{schedule_id}", response_model=ScheduleOut)
def update_schedule(
    schedule_id: int, body: ScheduleUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    s = db.get(MaintenanceSchedule, schedule_id)
    if s is None:
        raise HTTPException(404, "Schedule not found.")
    if s.status == "Completed":
        raise HTTPException(409, "A Completed schedule cannot be changed.")

    changes = body.model_dump(exclude_unset=True)
    new_status = changes.get("status", s.status)
    new_notes = changes.get("notes", s.notes)
    if new_status == "Deferred" and not (new_notes or "").strip():
        raise HTTPException(400, "A reason is required to defer: send it in 'notes'.")
    if new_status == "Scheduled" and s.status != "Scheduled" and _open_schedule_id(db, s.asset_id, s.id):
        raise HTTPException(409, "This asset already has another Scheduled inspection.")

    before = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in
              {"status": s.status, "inspection_date": s.inspection_date, "assigned_to": s.assigned_to, "notes": s.notes}.items()}
    for key, value in changes.items():
        setattr(s, key, value)
    after = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in changes.items()}
    _audit(db, user, "schedule_updated", s, {"before": before, "changes": after})
    db.commit()
    db.refresh(s)
    return _out(s, db.get(Asset, s.asset_id))
