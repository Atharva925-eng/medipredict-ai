"""Maintenance priority queue (feature 2)."""

import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.deps import resolve_date
from backend.app.core.rules import CRITICALITY_WEIGHT, priority_score
from backend.app.db.session import get_db
from backend.app.models.tables import Alert, Asset, DailyReading, MaintenanceSchedule, RiskPrediction
from backend.app.services.model_service import ensure_alerts, get_model_version
from backend.app.services.presenters import LOW_RISK_NOTE, schedule_brief

router = APIRouter(prefix="/api", tags=["queue"])


@router.get("/queue")
def priority_queue(
    as_of: dt.date | None = Query(None, alias="date"),
    flagged_only: bool = False,
    area: str | None = None,
    asset_type: str | None = None,
    db: Session = Depends(get_db),
):
    d = resolve_date(db, as_of)
    ensure_alerts(db, d)
    mv = get_model_version(db)

    stmt = (
        select(Alert, Asset)
        .select_from(Alert)
        .join(Asset, Asset.id == Alert.asset_id)
        .where(Alert.alert_date == d, Alert.model_version_id == mv.id)
    )
    if flagged_only:
        stmt = stmt.where(Alert.flagged.is_(True))
    if area:
        stmt = stmt.where(Asset.area == area)
    if asset_type:
        stmt = stmt.where(Asset.asset_type == asset_type)
    rows = db.execute(stmt).all()

    ids = [asset.id for _, asset in rows]
    latest_schedule: dict[int, MaintenanceSchedule] = {}
    days_since: dict[int, int] = {}
    if ids:
        for s in db.scalars(
            select(MaintenanceSchedule)
            .where(MaintenanceSchedule.asset_id.in_(ids))
            .order_by(MaintenanceSchedule.created_at.desc(), MaintenanceSchedule.id.desc())
        ):
            latest_schedule.setdefault(s.asset_id, s)
        days_since = dict(
            db.execute(
                select(DailyReading.asset_id, DailyReading.days_since_last_service).where(
                    DailyReading.reading_date == d, DailyReading.asset_id.in_(ids)
                )
            ).all()
        )

    items = []
    for alert, asset in rows:
        low = alert.risk_level == "Low"
        ds = days_since.get(asset.id)
        items.append(
            {
                "alert_id": alert.id,
                "asset_code": asset.asset_code,
                "asset_name": asset.asset_name,
                "asset_type": asset.asset_type,
                "area": asset.area,
                "criticality": asset.criticality,
                "criticality_label": asset.criticality_label,
                "risk_probability": alert.risk_probability,
                "risk_level": alert.risk_level,
                "flagged": alert.flagged,
                "priority_score": round(priority_score(alert.risk_probability, asset.criticality), 4),
                "explanation": alert.explanation,
                "top_check": (alert.inspection_priorities[0] if (not low and alert.inspection_priorities) else None),
                "days_since_last_service": ds,
                "service_interval_days": asset.service_interval_days,
                "service_overdue_days": (ds - asset.service_interval_days) if ds is not None else None,
                "latest_schedule": schedule_brief(latest_schedule.get(asset.id)),
            }
        )
    items.sort(key=lambda x: (-x["priority_score"], -x["criticality"], x["asset_code"]))
    for i, item in enumerate(items, start=1):
        item["rank"] = i

    all_codes = set(db.scalars(select(Asset.asset_code)))
    scored_codes = set(
        db.scalars(
            select(Asset.asset_code)
            .select_from(RiskPrediction)
            .join(Asset, Asset.id == RiskPrediction.asset_id)
            .where(RiskPrediction.prediction_date == d)
        )
    )

    return {
        "as_of_date": d,
        "alert_threshold": mv.alert_threshold,
        "count": len(items),
        "ranking_rule": "priority_score = risk_probability x criticality weight "
        + str({k: v for k, v in CRITICALITY_WEIGHT.items()})
        + " (weights by criticality 1, 2, 3). A ranking aid, not a probability.",
        "unscored_assets": sorted(all_codes - scored_codes),
        "note": "SIMULATED data. Ranking supports, and never replaces, staff judgment. " + LOW_RISK_NOTE,
        "items": items,
    }
