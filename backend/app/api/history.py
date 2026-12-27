"""Prediction history and trends (feature 3)."""

import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.deps import get_asset_or_404, resolve_date
from backend.app.core.rules import TREND_WINDOW, trend_direction
from backend.app.db.session import get_db
from backend.app.models.tables import Alert, MaintenanceEvent, MaintenanceSchedule, RiskPrediction
from backend.app.services.model_service import get_model_version
from backend.app.services.presenters import asset_dict

router = APIRouter(prefix="/api/assets", tags=["history"])


@router.get("/{code}/history")
def asset_history(
    code: str,
    end: dt.date | None = None,
    days: int = Query(180, ge=14, le=1100),
    db: Session = Depends(get_db),
):
    asset = get_asset_or_404(db, code)
    d_end = resolve_date(db, end)
    d_start = d_end - dt.timedelta(days=days)
    mv = get_model_version(db)

    points = db.execute(
        select(RiskPrediction.prediction_date, RiskPrediction.risk_probability, RiskPrediction.risk_level)
        .where(
            RiskPrediction.asset_id == asset.id,
            RiskPrediction.model_version_id == mv.id,
            RiskPrediction.prediction_date >= d_start,
            RiskPrediction.prediction_date <= d_end,
        )
        .order_by(RiskPrediction.prediction_date)
    ).all()

    newest_first = list(
        db.scalars(
            select(RiskPrediction.risk_probability)
            .where(
                RiskPrediction.asset_id == asset.id,
                RiskPrediction.model_version_id == mv.id,
                RiskPrediction.prediction_date <= d_end,
            )
            .order_by(RiskPrediction.prediction_date.desc())
            .limit(2 * TREND_WINDOW)
        )
    )
    if len(newest_first) >= 2 * TREND_WINDOW:
        recent = sum(newest_first[:TREND_WINDOW]) / TREND_WINDOW
        previous = sum(newest_first[TREND_WINDOW:]) / TREND_WINDOW
        trend = {
            "direction": trend_direction(recent, previous),
            "recent_mean": round(recent, 4),
            "previous_mean": round(previous, 4),
            "change": round(recent - previous, 4),
            "rule": f"Mean risk of the last {TREND_WINDOW} scored days versus the {TREND_WINDOW} before.",
        }
    else:
        trend = {"direction": "insufficient data"}

    markers = []
    for e in db.scalars(
        select(MaintenanceEvent)
        .where(
            MaintenanceEvent.asset_id == asset.id,
            MaintenanceEvent.event_date >= d_start,
            MaintenanceEvent.event_date <= d_end,
        )
        .order_by(MaintenanceEvent.event_date)
    ):
        markers.append(
            {"date": e.event_date, "type": e.event_type, "description": e.description, "source": "event_log"}
        )
    for s in db.scalars(
        select(MaintenanceSchedule).where(
            MaintenanceSchedule.asset_id == asset.id,
            MaintenanceSchedule.status == "Completed",
            MaintenanceSchedule.inspection_date >= d_start,
            MaintenanceSchedule.inspection_date <= d_end,
        )
    ):
        markers.append(
            {
                "date": s.inspection_date,
                "type": "inspection_completed",
                "description": f"Inspection completed (schedule #{s.id})",
                "source": "schedule",
            }
        )
    markers.sort(key=lambda m: m["date"])

    alerts = [
        {
            "date": a.alert_date,
            "risk_level": a.risk_level,
            "risk_probability": a.risk_probability,
            "flagged": a.flagged,
            "explanation": a.explanation,
        }
        for a in db.scalars(
            select(Alert)
            .where(
                Alert.asset_id == asset.id,
                Alert.model_version_id == mv.id,
                Alert.alert_date >= d_start,
                Alert.alert_date <= d_end,
            )
            .order_by(Alert.alert_date)
        )
    ]

    schedules = [
        {
            "id": s.id,
            "status": s.status,
            "inspection_date": s.inspection_date,
            "assigned_to": s.assigned_to,
            "notes": s.notes,
        }
        for s in db.scalars(
            select(MaintenanceSchedule)
            .where(MaintenanceSchedule.asset_id == asset.id)
            .order_by(MaintenanceSchedule.inspection_date.desc())
        )
    ]

    return {
        "asset": asset_dict(asset),
        "start_date": d_start,
        "end_date": d_end,
        "alert_threshold": mv.alert_threshold,
        "high_threshold": mv.alert_threshold * mv.high_multiple,
        "points": [{"date": p_date, "risk_probability": p, "risk_level": lv} for p_date, p, lv in points],
        "trend": trend,
        "markers": markers,
        "stored_alerts": alerts,
        "schedules": schedules,
        "note": (
            "SIMULATED data. Days when the asset was out of service have no score. "
            "Completed inspections are shown as markers but do not change the risk score; "
            "the model only uses sensor readings and days since the last service."
        ),
    }
