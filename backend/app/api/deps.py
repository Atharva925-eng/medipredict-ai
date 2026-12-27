"""Shared helpers for API routes."""

import datetime as dt

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models.tables import Asset, RiskPrediction


def resolve_date(db: Session, requested: dt.date | None) -> dt.date:
    """The requested date, or the latest scored date. 404 if nothing is scored on that date."""
    latest = db.scalar(select(func.max(RiskPrediction.prediction_date)))
    if latest is None:
        raise HTTPException(503, "No risk scores in the database. Run scripts/seed_database.py.")
    if requested is None:
        return latest
    found = db.scalar(
        select(func.count()).select_from(RiskPrediction).where(RiskPrediction.prediction_date == requested)
    )
    if not found:
        raise HTTPException(404, f"No risk scores exist for {requested}. See /api/dates for the available range.")
    return requested


def get_asset_or_404(db: Session, code: str) -> Asset:
    asset = db.scalar(select(Asset).where(Asset.asset_code == code))
    if asset is None:
        raise HTTPException(404, f"Asset '{code}' not found.")
    return asset
