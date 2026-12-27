"""Equipment list and equipment detail."""

import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from backend.app.api.deps import get_asset_or_404, resolve_date
from backend.app.db.session import get_db
from backend.app.models.tables import Asset, DailyReading, RiskPrediction
from backend.app.services.model_service import get_model_version
from backend.app.services.presenters import asset_dict

router = APIRouter(prefix="/api/assets", tags=["assets"])


@router.get("")
def list_assets(
    as_of: dt.date | None = Query(None, alias="date"),
    area: str | None = None,
    asset_type: str | None = None,
    search: str | None = None,
    db: Session = Depends(get_db),
):
    d = resolve_date(db, as_of)
    mv = get_model_version(db)
    stmt = (
        select(Asset, RiskPrediction.risk_probability, RiskPrediction.risk_level)
        .select_from(Asset)
        .outerjoin(
            RiskPrediction,
            and_(
                RiskPrediction.asset_id == Asset.id,
                RiskPrediction.prediction_date == d,
                RiskPrediction.model_version_id == mv.id,
            ),
        )
        .order_by(Asset.asset_code)
    )
    if area:
        stmt = stmt.where(Asset.area == area)
    if asset_type:
        stmt = stmt.where(Asset.asset_type == asset_type)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(or_(Asset.asset_code.ilike(like), Asset.asset_name.ilike(like)))

    items = []
    for asset, prob, level in db.execute(stmt).all():
        item = asset_dict(asset)
        item["risk_probability"] = prob
        item["risk_level"] = level
        items.append(item)
    return {"as_of_date": d, "count": len(items), "items": items}


@router.get("/{code}")
def asset_detail(code: str, as_of: dt.date | None = Query(None, alias="date"), db: Session = Depends(get_db)):
    asset = get_asset_or_404(db, code)
    d = resolve_date(db, as_of)
    mv = get_model_version(db)

    pred = db.scalar(
        select(RiskPrediction).where(
            RiskPrediction.asset_id == asset.id,
            RiskPrediction.prediction_date == d,
            RiskPrediction.model_version_id == mv.id,
        )
    )
    reading = db.scalar(
        select(DailyReading).where(DailyReading.asset_id == asset.id, DailyReading.reading_date == d)
    )

    out = asset_dict(asset)
    out["as_of_date"] = d
    out["risk_probability"] = pred.risk_probability if pred else None
    out["risk_level"] = pred.risk_level if pred else None
    out["scored_on_date"] = pred is not None
    out["reading"] = None
    out["service_status"] = None
    if reading:
        out["reading"] = {
            "usage_hours_today": reading.usage_hours_today,
            "cumulative_operating_hours": reading.cumulative_operating_hours,
            "temperature_c": reading.temperature_c,
            "vibration_mm_s": reading.vibration_mm_s,
            "error_count_daily": reading.error_count_daily,
            "ambient_humidity_pct": reading.ambient_humidity_pct,
        }
        overdue_days = reading.days_since_last_service - asset.service_interval_days
        out["service_status"] = {
            "days_since_last_service": reading.days_since_last_service,
            "service_interval_days": asset.service_interval_days,
            "overdue_days": overdue_days,
            "is_overdue": overdue_days > 0,
        }
    return out
