"""
Checks for Stage E (database tables and loaded data).
Needs PostgreSQL running and the seed script already executed.
Run from the project root:  python -m pytest tests -v
"""

import json
from datetime import date

import pandas as pd
import pytest
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError

from ml.src import config

EXPECTED_TABLES = {
    "users", "import_batches", "model_versions", "assets", "daily_readings", "maintenance_events",
    "risk_predictions", "alerts", "maintenance_schedules", "audit_logs",
}


@pytest.fixture(scope="module")
def db():
    try:
        from backend.app.db.session import SessionLocal, engine

        with engine.connect():
            pass
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Database not available: {type(exc).__name__}")
    with SessionLocal() as session:
        yield session


@pytest.fixture(scope="module")
def tables():
    from backend.app.models import tables

    return tables


def _count(db, model, *conditions):
    return db.scalar(select(func.count()).select_from(model).where(*conditions))


def test_all_tables_exist(db):
    from backend.app.db.session import engine

    assert EXPECTED_TABLES.issubset(set(inspect(engine).get_table_names()))


def test_asset_composition(db, tables):
    rows = db.execute(select(tables.Asset.asset_type, func.count()).group_by(tables.Asset.asset_type)).all()
    assert dict(rows) == {
        "Ventilator": 6, "Generator": 2, "UPS": 2, "HVAC Air Handling Unit": 1, "Medical Gas Compressor": 1,
    }


def test_readings_match_source_file(db, tables):
    n_csv = len(pd.read_csv(config.DEMO_READINGS_FILE))
    assert _count(db, tables.DailyReading) == n_csv


def test_events_match_source_file(db, tables):
    n_csv = len(pd.read_csv(config.DEMO_EVENTS_FILE))
    assert _count(db, tables.MaintenanceEvent) == n_csv


def test_predictions_match_source_file(db, tables):
    n_csv = len(pd.read_csv(config.DEMO_RISK_HISTORY_FILE))
    assert _count(db, tables.RiskPrediction) == n_csv


def test_alerts_match_model_output(db, tables):
    payload = json.loads(config.DEMO_ALERTS_FILE.read_text(encoding="utf-8"))
    latest = date.fromisoformat(payload["as_of_date"])
    assert _count(db, tables.Alert, tables.Alert.alert_date == latest) == 12
    stored = {
        code: (prob, level, text)
        for code, prob, level, text in db.execute(
            select(tables.Asset.asset_code, tables.Alert.risk_probability,
                   tables.Alert.risk_level, tables.Alert.explanation)
            .join(tables.Alert, tables.Alert.asset_id == tables.Asset.id)
            .where(tables.Alert.alert_date == latest)
        )
    }
    for a in payload["alerts"]:
        prob, level, text = stored[a["asset_id"]]
        assert abs(prob - a["risk_probability"]) < 1e-9
        assert level == a["risk_level"]
        assert text == a["explanation"]


def test_seed_rows_are_labelled_simulated(db, tables):
    for model in (tables.Asset, tables.DailyReading, tables.MaintenanceEvent, tables.RiskPrediction):
        assert _count(db, model, model.data_source != "simulated") == 0
        assert _count(db, model, model.batch_id.is_not(None)) == 0


def test_database_rejects_invalid_schedule_status(db, tables):
    asset_id = db.scalar(select(tables.Asset.id).limit(1))
    db.add(tables.MaintenanceSchedule(asset_id=asset_id, inspection_date=date(2027, 1, 5), status="Bogus"))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_database_rejects_imported_asset_without_batch(db, tables):
    db.add(
        tables.Asset(
            asset_code="TEST-NOBATCH", asset_name="Test", asset_type="UPS", area="ICU", model_type="Standard",
            install_year=2020, serial_number="SN-TEST", criticality=2, criticality_label="Medium",
            service_interval_days=120, data_source="imported", batch_id=None,
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_database_rejects_duplicate_reading(db, tables):
    first = db.execute(select(tables.DailyReading).limit(1)).scalar_one()
    db.add(
        tables.DailyReading(
            asset_id=first.asset_id, reading_date=first.reading_date, usage_hours_today=1.0,
            cumulative_operating_hours=1.0, days_since_last_service=1, temperature_c=1.0,
            vibration_mm_s=1.0, error_count_daily=0, ambient_humidity_pct=50.0, data_source="simulated",
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
