"""Health, available dates and the dashboard summary."""

import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.app.api.deps import resolve_date
from backend.app.api.auth_deps import get_current_user
from backend.app.core.rules import SHOWCASE_DATE
from backend.app.db.session import get_db
from backend.app.models.tables import Asset, DailyReading, MaintenanceSchedule, RiskPrediction
from backend.app.services.model_service import get_model_version
from ml.src import config

router = APIRouter(prefix="/api", tags=["system"])

SNAPSHOT_NOTE = "SIMULATED data. Dates are simulated snapshots, not real hospital records."


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "database": "connected",
        "model_file_present": config.MODEL_V2_FILE.exists(),
        "note": SNAPSHOT_NOTE,
    }


@router.get("/dates", dependencies=[Depends(get_current_user)])
def dates(db: Session = Depends(get_db)):
    first, latest = db.execute(
        select(func.min(RiskPrediction.prediction_date), func.max(RiskPrediction.prediction_date))
    ).one()
    return {"first_date": first, "latest_date": latest, "showcase_date": SHOWCASE_DATE, "note": SNAPSHOT_NOTE}


@router.get("/dashboard", dependencies=[Depends(get_current_user)])
def dashboard(as_of: dt.date | None = Query(None, alias="date"), db: Session = Depends(get_db)):
    d = resolve_date(db, as_of)
    mv = get_model_version(db)

    rows = db.execute(
        select(RiskPrediction.risk_probability, RiskPrediction.risk_level, Asset.area)
        .select_from(RiskPrediction)
        .join(Asset, Asset.id == RiskPrediction.asset_id)
        .where(RiskPrediction.prediction_date == d, RiskPrediction.model_version_id == mv.id)
    ).all()

    levels = {"Low": 0, "Medium": 0, "High": 0}
    by_area: dict[str, list[float]] = {}
    for p, level, area in rows:
        levels[level] += 1
        by_area.setdefault(area, []).append(p)
    average_by_area = sorted(
        (
            {"area": a, "average_risk": round(sum(v) / len(v), 4), "assets": len(v)}
            for a, v in by_area.items()
        ),
        key=lambda x: -x["average_risk"],
    )

    total_assets = db.scalar(select(func.count()).select_from(Asset))
    overdue = db.scalar(
        select(func.count())
        .select_from(DailyReading)
        .join(Asset, Asset.id == DailyReading.asset_id)
        .where(DailyReading.reading_date == d, DailyReading.days_since_last_service > Asset.service_interval_days)
    )
    status_counts = dict(
        db.execute(select(MaintenanceSchedule.status, func.count()).group_by(MaintenanceSchedule.status)).all()
    )
    past_due = db.scalar(
        select(func.count())
        .select_from(MaintenanceSchedule)
        .where(MaintenanceSchedule.status == "Scheduled", MaintenanceSchedule.inspection_date < d)
    )

    return {
        "as_of_date": d,
        "alert_threshold": mv.alert_threshold,
        "total_assets": total_assets,
        "scored_assets": len(rows),
        "levels": levels,
        "flagged_assets": levels["Medium"] + levels["High"],
        "service_overdue_assets": overdue,
        "expected_failures_next_30d": round(sum(p for p, _, _ in rows), 2),
        "expected_failures_note": "Sum of the assets' probabilities. A statistical expectation, not a forecast of named failures.",
        "average_risk_by_area": average_by_area,
        "schedules": {
            "Scheduled": status_counts.get("Scheduled", 0),
            "Completed": status_counts.get("Completed", 0),
            "Deferred": status_counts.get("Deferred", 0),
            "scheduled_but_past_due": past_due,
        },
        "note": SNAPSHOT_NOTE,
    }
