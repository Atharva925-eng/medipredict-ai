"""
Model loading and on-demand explainable alerts.

If alerts for a date are not stored yet, features are rebuilt from the database
readings (past data only), the saved model scores them, SHAP explains them, and the
alerts are stored so the next request is fast.
"""

import datetime as dt
from functools import lru_cache

import joblib
import pandas as pd
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from backend.app.core.rules import MODEL_VERSION_NAME
from backend.app.models.tables import Alert, Asset, DailyReading, ModelVersion, RiskPrediction
from ml.src import config
from ml.src import modeling  # noqa: F401  (needed to load the saved model file)
from ml.src.explain import RiskExplainer
from ml.src.features_v2 import FEATURE_COLUMNS_V2, build_features_v2


class ModelNotReady(RuntimeError):
    """Raised when the saved model or its background sample is missing."""


@lru_cache
def get_explainer() -> RiskExplainer:
    for f in (config.MODEL_V2_FILE, config.PROCESSED_TRAIN_FEATURES_V2):
        if not f.exists():
            raise ModelNotReady(f"Missing {f.name}. Run the Stage C2 script (ml/scripts/07_improve_features.py).")
    bundle = joblib.load(config.MODEL_V2_FILE)
    feats = pd.read_csv(config.PROCESSED_TRAIN_FEATURES_V2, parse_dates=["date"])
    train = feats[feats["split"] == "train"]
    background = train.sample(n=min(3000, len(train)), random_state=config.RANDOM_SEED)
    return RiskExplainer(bundle, background)


def get_model_version(db: Session) -> ModelVersion:
    mv = db.scalar(select(ModelVersion).where(ModelVersion.version_name == MODEL_VERSION_NAME))
    if mv is None:
        raise ModelNotReady("Model version not found in the database. Run scripts/seed_database.py.")
    return mv


READING_COLUMNS = [
    "asset_id", "date", "usage_hours_today", "cumulative_operating_hours",
    "days_since_last_service", "service_interval_days", "temperature_c",
    "vibration_mm_s", "error_count_daily", "ambient_humidity_pct",
]


def explain_live(db: Session, asset_codes: list[str], as_of: dt.date) -> list[dict]:
    """Score and explain the given assets on one date, using database readings up to that date."""
    assets = db.execute(select(Asset).where(Asset.asset_code.in_(asset_codes))).scalars().all()
    if not assets:
        return []

    stmt = (
        select(
            Asset.asset_code, DailyReading.reading_date, DailyReading.usage_hours_today,
            DailyReading.cumulative_operating_hours, DailyReading.days_since_last_service,
            Asset.service_interval_days, DailyReading.temperature_c, DailyReading.vibration_mm_s,
            DailyReading.error_count_daily, DailyReading.ambient_humidity_pct,
        )
        .select_from(DailyReading)
        .join(Asset, Asset.id == DailyReading.asset_id)
        .where(Asset.asset_code.in_(asset_codes), DailyReading.reading_date <= as_of)
    )
    readings = pd.DataFrame([tuple(r) for r in db.execute(stmt).all()], columns=READING_COLUMNS)
    if readings.empty:
        return []
    readings["date"] = pd.to_datetime(readings["date"])

    assets_df = pd.DataFrame(
        [{"asset_id": a.asset_code, "asset_type": a.asset_type, "install_year": a.install_year} for a in assets]
    )
    feats = build_features_v2(readings, assets_df)
    feats = feats[feats["date"] == pd.Timestamp(as_of)].dropna(subset=FEATURE_COLUMNS_V2)
    if feats.empty:
        return []
    return get_explainer().explain(feats)


def ensure_alerts(db: Session, as_of: dt.date) -> None:
    """Create and store alerts for every asset scored on `as_of` that has none yet."""
    mv = get_model_version(db)
    scored = db.execute(
        select(Asset.id, Asset.asset_code)
        .select_from(Asset)
        .join(RiskPrediction, RiskPrediction.asset_id == Asset.id)
        .where(RiskPrediction.prediction_date == as_of, RiskPrediction.model_version_id == mv.id)
    ).all()
    have = set(
        db.scalars(select(Alert.asset_id).where(Alert.alert_date == as_of, Alert.model_version_id == mv.id))
    )
    missing = {code: asset_id for asset_id, code in scored if asset_id not in have}
    if not missing:
        return

    rows = []
    for a in explain_live(db, list(missing), as_of):
        rows.append(
            dict(
                asset_id=missing[a["asset_id"]], alert_date=as_of,
                risk_probability=a["risk_probability"], risk_level=a["risk_level"],
                alert_threshold=a["alert_threshold"], flagged=a["flagged"],
                explanation=a["explanation"], drivers=a["drivers"],
                reducing_factors=a["reducing_factors"],
                inspection_priorities=a["inspection_priorities"],
                disclaimer=a["disclaimer"], model_version_id=mv.id,
            )
        )
    if rows:
        db.execute(pg_insert(Alert).values(rows).on_conflict_do_nothing(constraint="uq_alerts"))
        db.commit()
