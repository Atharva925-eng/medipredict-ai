"""
Load the SIMULATED demo data and the model's real output into PostgreSQL.

Loads: assets, daily readings, maintenance events, daily risk predictions and the
12 latest explainable alerts. Rows are tagged data_source = 'simulated'.

Run from the project root:
    python scripts/seed_database.py            (first time)
    python scripts/seed_database.py --reset    (delete simulated rows and reload)

--reset removes ONLY rows with data_source = 'simulated' and everything linked to those
assets (including maintenance schedules staff created for them). Imported data is kept.
"""

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import joblib
import pandas as pd
from sqlalchemy import delete, func, insert, select

from ml.src import config
from ml.src import modeling  # noqa: F401  (needed to load the saved model file)
from backend.app.db.session import SessionLocal
from backend.app.models.tables import (
    Alert,
    Asset,
    AuditLog,
    DailyReading,
    MaintenanceEvent,
    MaintenanceSchedule,
    ModelVersion,
    RiskPrediction,
)

MODEL_VERSION_NAME = "risk_model_v2"
CHUNK = 5000


def to_date(value) -> date:
    return date.fromisoformat(str(value)[:10])


def bulk_insert(session, model, rows) -> int:
    for i in range(0, len(rows), CHUNK):
        session.execute(insert(model), rows[i : i + CHUNK])
    return len(rows)


def check_inputs() -> None:
    needed = [
        config.DEMO_ASSETS_FILE, config.DEMO_READINGS_FILE, config.DEMO_EVENTS_FILE,
        config.DEMO_RISK_HISTORY_FILE, config.DEMO_ALERTS_FILE, config.MODEL_V2_FILE,
    ]
    for f in needed:
        if not f.exists():
            sys.exit(f"Missing {f}. Run the earlier stage scripts first.")


def reset_simulated(session) -> None:
    sim_ids = select(Asset.id).where(Asset.data_source == "simulated")
    for model in (MaintenanceSchedule, Alert, RiskPrediction, MaintenanceEvent, DailyReading):
        session.execute(delete(model).where(model.asset_id.in_(sim_ids)))
    session.execute(delete(Asset).where(Asset.data_source == "simulated"))


def upsert_model_version(session) -> int:
    bundle = joblib.load(config.MODEL_V2_FILE)
    fields = dict(
        model_name=str(bundle["model_name"]),
        feature_set=str(bundle["feature_set"]),
        alert_threshold=float(bundle["threshold"]),
        high_multiple=float(config.RISK_HIGH_MULTIPLE),
        note=str(bundle["note"]),
    )
    mv = session.scalar(select(ModelVersion).where(ModelVersion.version_name == MODEL_VERSION_NAME))
    if mv is None:
        mv = ModelVersion(version_name=MODEL_VERSION_NAME, **fields)
        session.add(mv)
    else:
        for k, v in fields.items():
            setattr(mv, k, v)
    session.flush()
    return mv.id


def main() -> None:
    reset = "--reset" in sys.argv
    check_inputs()

    with SessionLocal() as session:
        existing = session.scalar(
            select(func.count()).select_from(Asset).where(Asset.data_source == "simulated")
        )
        if existing and not reset:
            sys.exit(
                f"The database already has {existing} simulated assets. "
                "Run with --reset to delete the simulated rows and reload them."
            )
        if existing and reset:
            print("--reset: deleting existing SIMULATED rows (imported data is kept) ...")
            reset_simulated(session)

        model_version_id = upsert_model_version(session)

        # ---- assets
        assets = pd.read_csv(config.DEMO_ASSETS_FILE)
        rows = [
            dict(
                asset_code=str(r.asset_id), asset_name=str(r.asset_name), asset_type=str(r.asset_type),
                area=str(r.area), model_type=str(r.model_type), install_year=int(r.install_year),
                serial_number=str(r.serial_number), criticality=int(r.criticality),
                criticality_label=str(r.criticality_label),
                service_interval_days=int(r.service_interval_days), data_source="simulated",
            )
            for r in assets.itertuples()
        ]
        n_assets = bulk_insert(session, Asset, rows)
        id_map = dict(session.execute(select(Asset.asset_code, Asset.id)).all())

        # ---- readings
        readings = pd.read_csv(config.DEMO_READINGS_FILE)
        rows = [
            dict(
                asset_id=id_map[str(r.asset_id)], reading_date=to_date(r.date),
                usage_hours_today=float(r.usage_hours_today),
                cumulative_operating_hours=float(r.cumulative_operating_hours),
                days_since_last_service=int(r.days_since_last_service),
                temperature_c=float(r.temperature_c), vibration_mm_s=float(r.vibration_mm_s),
                error_count_daily=int(r.error_count_daily),
                ambient_humidity_pct=float(r.ambient_humidity_pct), data_source="simulated",
            )
            for r in readings.itertuples()
        ]
        n_readings = bulk_insert(session, DailyReading, rows)

        # ---- events
        events = pd.read_csv(config.DEMO_EVENTS_FILE)
        rows = [
            dict(
                asset_id=id_map[str(r.asset_id)], event_date=to_date(r.date),
                event_type=str(r.event_type), description=str(r.description), data_source="simulated",
            )
            for r in events.itertuples()
        ]
        n_events = bulk_insert(session, MaintenanceEvent, rows)

        # ---- risk predictions (daily history)
        history = pd.read_csv(config.DEMO_RISK_HISTORY_FILE)
        rows = [
            dict(
                asset_id=id_map[str(r.asset_id)], prediction_date=to_date(r.date),
                risk_probability=float(r.risk_probability), risk_level=str(r.risk_level),
                model_version_id=model_version_id, data_source="simulated",
            )
            for r in history.itertuples()
        ]
        n_pred = bulk_insert(session, RiskPrediction, rows)

        # ---- alerts (latest day, with SHAP drivers)
        payload = json.loads(config.DEMO_ALERTS_FILE.read_text(encoding="utf-8"))
        rows = [
            dict(
                asset_id=id_map[a["asset_id"]], alert_date=to_date(a["date"]),
                risk_probability=float(a["risk_probability"]), risk_level=a["risk_level"],
                alert_threshold=float(a["alert_threshold"]), flagged=bool(a["flagged"]),
                explanation=a["explanation"], drivers=a["drivers"],
                reducing_factors=a["reducing_factors"],
                inspection_priorities=a["inspection_priorities"], disclaimer=a["disclaimer"],
                model_version_id=model_version_id,
            )
            for a in payload["alerts"]
        ]
        n_alerts = bulk_insert(session, Alert, rows)

        session.add(
            AuditLog(
                action="seed_simulated_data", entity="database",
                details={
                    "assets": n_assets, "readings": n_readings, "events": n_events,
                    "predictions": n_pred, "alerts": n_alerts, "reset": reset,
                },
            )
        )
        session.commit()

        print("SIMULATED data loaded into PostgreSQL:")
        print(f"  assets               {n_assets:>7,}")
        print(f"  daily_readings       {n_readings:>7,}")
        print(f"  maintenance_events   {n_events:>7,}")
        print(f"  risk_predictions     {n_pred:>7,}")
        print(f"  alerts               {n_alerts:>7,}")

        lo, hi = session.execute(
            select(func.min(RiskPrediction.prediction_date), func.max(RiskPrediction.prediction_date))
        ).one()
        print(f"\nRisk history covers {lo} to {hi}")
        print("Alerts by level (latest day):")
        for level, n in session.execute(
            select(Alert.risk_level, func.count()).group_by(Alert.risk_level).order_by(Alert.risk_level)
        ):
            print(f"  {level:<7} {n}")


if __name__ == "__main__":
    main()
