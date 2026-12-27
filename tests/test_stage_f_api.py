"""
Checks for Stage F (API). Needs PostgreSQL running with the seeded data.
Run from the project root:  python -m pytest tests -v

Note: the scheduling tests use assets VENT-04 and VENT-05. They fail with 409 if those assets
already have a Scheduled inspection created by hand; delete or complete it first.
"""

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from backend.app.core.rules import SHOWCASE_DATE, priority_score, trend_direction
from backend.app.main import app
from backend.app.models.tables import Alert, Asset, AuditLog, MaintenanceSchedule, RiskPrediction

SHOW = SHOWCASE_DATE.isoformat()
LEVELS = {"Low", "Medium", "High"}


@pytest.fixture(scope="module")
def client():
    try:
        from backend.app.db.session import engine

        with engine.connect():
            pass
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Database not available: {type(exc).__name__}")
    return TestClient(app)


@pytest.fixture
def created_schedules():
    ids = []
    yield ids
    from backend.app.db.session import SessionLocal

    if ids:
        with SessionLocal() as db:
            db.execute(
                delete(AuditLog).where(
                    AuditLog.entity == "maintenance_schedule", AuditLog.entity_id.in_([str(i) for i in ids])
                )
            )
            db.execute(delete(MaintenanceSchedule).where(MaintenanceSchedule.id.in_(ids)))
            db.commit()


def test_health_and_docs(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["database"] == "connected"
    assert client.get("/docs").status_code == 200
    assert "/api/queue" in client.get("/openapi.json").json()["paths"]


def test_dates(client):
    j = client.get("/api/dates").json()
    assert j["first_date"] == "2024-01-31"
    assert j["latest_date"] == "2026-12-25"
    assert j["showcase_date"] == SHOW


def test_dashboard_matches_known_seed_data(client):
    show = client.get(f"/api/dashboard?date={SHOW}").json()
    assert show["total_assets"] == 12 and show["scored_assets"] == 12
    assert sum(show["levels"].values()) == 12
    assert show["flagged_assets"] == 4
    latest = client.get("/api/dashboard").json()
    assert latest["as_of_date"] == "2026-12-25"
    assert latest["flagged_assets"] == 1
    assert {a["area"] for a in latest["average_risk_by_area"]}


def test_bad_dates_are_rejected(client):
    assert client.get("/api/dashboard?date=2023-01-01").status_code == 404
    assert client.get("/api/dashboard?date=not-a-date").status_code == 422
    assert client.get("/api/assets/NOPE-99").status_code == 404


def test_priority_score_prefers_critical_assets():
    assert priority_score(0.2, 3) > priority_score(0.2, 2) > priority_score(0.2, 1)
    assert priority_score(0.15, 3) > priority_score(0.25, 1)


def test_trend_direction():
    assert trend_direction(0.20, 0.10) == "rising"
    assert trend_direction(0.10, 0.20) == "falling"
    assert trend_direction(0.15, 0.14) == "stable"


def test_queue_is_ranked_and_consistent(client):
    j = client.get(f"/api/queue?date={SHOW}").json()
    items = j["items"]
    assert len(items) == 12 and j["unscored_assets"] == []
    assert [i["rank"] for i in items] == list(range(1, 13))
    scores = [i["priority_score"] for i in items]
    assert scores == sorted(scores, reverse=True)
    for i in items:
        assert abs(i["priority_score"] - priority_score(i["risk_probability"], i["criticality"])) < 5e-4
        if i["risk_level"] == "Low":
            assert i["top_check"] is None
    assert sum(1 for i in items if i["flagged"]) == 4
    only = client.get(f"/api/queue?date={SHOW}&flagged_only=true").json()
    assert only["count"] == 4


def test_live_explanation_matches_stored_alert():
    """The on-demand path (database readings -> features -> model -> SHAP) must agree with the offline alert."""
    from backend.app.db.session import SessionLocal
    from backend.app.services.model_service import explain_live

    day = dt.date(2026, 12, 25)
    with SessionLocal() as db:
        stored = db.execute(
            select(Alert).join(Asset, Asset.id == Alert.asset_id).where(
                Asset.asset_code == "MGC-01", Alert.alert_date == day
            )
        ).scalar_one()
        live = explain_live(db, ["MGC-01"], day)
    assert len(live) == 1
    assert abs(live[0]["risk_probability"] - stored.risk_probability) < 5e-4
    assert live[0]["risk_level"] == stored.risk_level
    assert [d["group"] for d in live[0]["drivers"]] == [d["group"] for d in stored.drivers]


def test_alerts_created_on_demand_match_scores(client):
    j = client.get(f"/api/alerts?date={SHOW}").json()
    assert j["count"] == 12
    from backend.app.db.session import SessionLocal

    thr = j["alert_threshold"]
    with SessionLocal() as db:
        stored = {
            code: (p, lv)
            for code, p, lv in db.execute(
                select(Asset.asset_code, RiskPrediction.risk_probability, RiskPrediction.risk_level)
                .select_from(RiskPrediction)
                .join(Asset, Asset.id == RiskPrediction.asset_id)
                .where(RiskPrediction.prediction_date == SHOWCASE_DATE)
            )
        }
    for a in j["items"]:
        p, lv = stored[a["asset_code"]]
        assert abs(a["risk_probability"] - p) < 5e-4
        near_edge = min(abs(p - thr), abs(p - 2 * thr)) < 1e-3
        assert a["risk_level"] == lv or near_edge
        assert a["risk_level"] in LEVELS and a["disclaimer"]
        if a["risk_level"] == "Low":
            assert a["inspection_priorities"] == []
    assert sum(1 for a in j["items"] if a["flagged"]) == 4


def test_single_alert(client):
    a = client.get("/api/alerts/MGC-01?date=2026-12-25").json()
    assert a["risk_level"] == "Medium" and a["explanation"].startswith("Medium risk")
    assert a["inspection_priorities"]
    low = client.get("/api/alerts/VENT-06?date=2026-12-25").json()
    assert low["risk_level"] == "Low"
    assert low["inspection_priorities"] == [] and low["inspection_note"]
    assert client.get("/api/alerts/NOPE-99").status_code == 404


def test_history(client):
    j = client.get("/api/assets/GEN-01/history?days=120").json()
    dates = [p["date"] for p in j["points"]]
    assert dates and dates == sorted(dates)
    assert j["trend"]["direction"] in {"rising", "falling", "stable"}
    assert abs(j["alert_threshold"] - 0.15) < 0.01
    assert j["high_threshold"] > j["alert_threshold"]
    longer = client.get(f"/api/assets/GEN-01/history?end={SHOW}&days=365").json()
    assert longer["markers"]
    assert {m["type"] for m in longer["markers"]} <= {
        "preventive_service", "failure", "corrective_repair", "inspection", "inspection_completed"
    }
    assert client.get("/api/assets/NOPE-99/history").status_code == 404


def test_schedule_lifecycle(client, created_schedules):
    r = client.post("/api/schedules", json={
        "asset_code": "VENT-04", "inspection_date": "2026-07-15", "assigned_to": "Technician A"})
    assert r.status_code == 201
    s = r.json()
    created_schedules.append(s["id"])
    assert s["status"] == "Scheduled"

    dup = client.post("/api/schedules", json={"asset_code": "VENT-04", "inspection_date": "2026-07-16"})
    assert dup.status_code == 409

    assert client.patch(f"/api/schedules/{s['id']}", json={"status": "Deferred"}).status_code == 400
    r = client.patch(f"/api/schedules/{s['id']}", json={"status": "Deferred", "notes": "Spare part on order"})
    assert r.status_code == 200 and r.json()["status"] == "Deferred"

    r = client.patch(f"/api/schedules/{s['id']}", json={"status": "Scheduled", "inspection_date": "2026-07-20"})
    assert r.status_code == 200 and r.json()["status"] == "Scheduled"

    r = client.patch(f"/api/schedules/{s['id']}", json={"status": "Completed"})
    assert r.status_code == 200 and r.json()["status"] == "Completed"
    assert client.patch(f"/api/schedules/{s['id']}", json={"notes": "late edit"}).status_code == 409

    listed = client.get("/api/schedules?status=Completed&asset_code=VENT-04").json()
    assert s["id"] in [x["id"] for x in listed]

    hist = client.get("/api/assets/VENT-04/history?end=2026-12-25&days=1100").json()
    marks = [m for m in hist["markers"] if m["type"] == "inspection_completed"]
    assert any(m["date"] == "2026-07-20" for m in marks)

    from backend.app.db.session import SessionLocal

    with SessionLocal() as db:
        n = len(db.scalars(select(AuditLog.id).where(
            AuditLog.entity == "maintenance_schedule", AuditLog.entity_id == str(s["id"]))).all())
    assert n == 4  # created, deferred, rescheduled, completed; the rejected edit is NOT logged


def test_schedule_validation(client):
    assert client.post("/api/schedules", json={"asset_code": "NOPE-99", "inspection_date": "2026-07-15"}).status_code == 404
    assert client.post("/api/schedules", json={"asset_code": "VENT-05", "inspection_date": "bad"}).status_code == 422
    assert client.patch("/api/schedules/999999", json={}).status_code == 422
    assert client.patch("/api/schedules/999999", json={"status": "Bogus"}).status_code == 422
    assert client.patch("/api/schedules/999999", json={"notes": "x"}).status_code == 404
    other_alert = client.get("/api/alerts/MGC-01?date=2026-12-25").json()["alert_id"]
    r = client.post("/api/schedules", json={
        "asset_code": "VENT-05", "inspection_date": "2026-07-15", "alert_id": other_alert})
    assert r.status_code == 400
