"""Explainable alerts (feature 1)."""

import datetime as dt
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.deps import get_asset_or_404, resolve_date
from backend.app.db.session import get_db
from backend.app.models.tables import Alert, Asset
from backend.app.services.model_service import ensure_alerts, get_model_version
from backend.app.services.presenters import alert_dict

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("")
def list_alerts(
    as_of: dt.date | None = Query(None, alias="date"),
    flagged_only: bool = False,
    level: Literal["Low", "Medium", "High"] | None = None,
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
        .order_by(Alert.risk_probability.desc())
    )
    if flagged_only:
        stmt = stmt.where(Alert.flagged.is_(True))
    if level:
        stmt = stmt.where(Alert.risk_level == level)
    items = [alert_dict(a, asset) for a, asset in db.execute(stmt).all()]
    return {"as_of_date": d, "alert_threshold": mv.alert_threshold, "count": len(items), "items": items}


@router.get("/{code}")
def get_alert(code: str, as_of: dt.date | None = Query(None, alias="date"), db: Session = Depends(get_db)):
    asset = get_asset_or_404(db, code)
    d = resolve_date(db, as_of)
    ensure_alerts(db, d)
    mv = get_model_version(db)
    alert = db.scalar(
        select(Alert).where(
            Alert.asset_id == asset.id, Alert.alert_date == d, Alert.model_version_id == mv.id
        )
    )
    if alert is None:
        raise HTTPException(404, f"{code} has no risk score on {d} (for example, it was out of service).")
    return alert_dict(alert, asset)
