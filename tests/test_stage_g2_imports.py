"""
Checks for Stage G2 (administrator-only CSV import). Needs PostgreSQL, the seeded data and a strong SECRET_KEY.
Test data uses asset codes starting with TESTIMP- and file names starting with test_; all of it is removed afterwards.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from backend.app.main import app
from backend.app.models.tables import Asset, AuditLog, DailyReading, ImportBatch, MaintenanceEvent
from backend.app.services import importer

ASSET_HEADER = "asset_code,asset_name,asset_type,area,install_year,criticality,service_interval_days,model_type,serial_number"
READING_HEADER = (
    "asset_code,reading_date,usage_hours_today,cumulative_operating_hours,days_since_last_service,"
    "temperature_c,vibration_mm_s,error_count_daily,ambient_humidity_pct"
)
EVENT_HEADER = "asset_code,event_date,event_type,description"
GOOD_ASSETS = "\n".join(
    [
        ASSET_HEADER,
        "testimp-a1,Test Ventilator A,Ventilator,ICU,2020,3,90,Model-A,SN-A1",
        "TESTIMP-A2,Test UPS B,ups,Emergency,2019,2,120,,",
    ]
)


def _cleanup():
    from backend.app.db.session import SessionLocal

    with SessionLocal() as db:
        batch_ids = list(
            db.scalars(select(ImportBatch.id).where(ImportBatch.source_name.like("test\\_%", escape="\\")))
        )
        db.execute(delete(Asset).where(Asset.asset_code.like("TESTIMP-%")))
        if batch_ids:
            db.execute(delete(DailyReading).where(DailyReading.batch_id.in_(batch_ids)))
            db.execute(delete(MaintenanceEvent).where(MaintenanceEvent.batch_id.in_(batch_ids)))
            db.execute(delete(Asset).where(Asset.batch_id.in_(batch_ids)))
            db.execute(
                delete(AuditLog).where(
                    AuditLog.entity == "import_batch", AuditLog.entity_id.in_([str(i) for i in batch_ids])
                )
            )
            db.execute(delete(ImportBatch).where(ImportBatch.id.in_(batch_ids)))
        db.commit()
    for i in batch_ids:
        importer.delete_staged(i)


def _count(model, *conditions):
    from backend.app.db.session import SessionLocal

    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model).where(*conditions))


def upload(client, data_type, text, name):
    return client.post(
        "/api/imports", data={"data_type": data_type}, files={"file": (name, text.encode("utf-8"), "text/csv")}
    )


def run_import(client, data_type, text, name, accept=False):
    """Upload, validate with the suggested mapping and (if any row passes) commit. Returns (id, report, commit)."""
    up = upload(client, data_type, text, name)
    assert up.status_code == 201, up.text
    j = up.json()
    bid = j["batch"]["id"]
    v = client.post(f"/api/imports/{bid}/validate", json={"mapping": j["suggested_mapping"]})
    assert v.status_code == 200, v.text
    report = v.json()["report"]
    commit = None
    if report["rows_accepted"]:
        commit = client.post(
            f"/api/imports/{bid}/commit",
            json={"expected_rows_accepted": report["rows_accepted"], "accept_rejected_rows": accept,
                  "confirm_permission": True},
        )
    return bid, report, commit


@pytest.fixture(scope="module", autouse=True)
def clean_import_data(test_users):
    _cleanup()
    yield
    _cleanup()


@pytest.fixture(scope="module")
def anon(test_users):
    return TestClient(app)


@pytest.fixture(scope="module")
def admin(test_users, login):
    c = TestClient(app)
    c.headers.update(login(c, test_users["admin"], test_users["password"]))
    return c


@pytest.fixture(scope="module")
def tech(test_users, login):
    c = TestClient(app)
    c.headers.update(login(c, test_users["technician"], test_users["password"]))
    return c


@pytest.fixture(scope="module")
def imported_assets(admin):
    bid, report, commit = run_import(admin, "assets", GOOD_ASSETS, "test_assets_ok.csv")
    assert report["rows_accepted"] == 2 and report["rows_rejected"] == 0, report
    assert commit.status_code == 200, commit.text
    return bid


def test_import_endpoints_are_admin_only(anon, tech, admin):
    for client, expected in ((anon, 401), (tech, 403)):
        assert client.get("/api/imports").status_code == expected
        assert client.get("/api/imports/fields").status_code == expected
        assert upload(client, "assets", GOOD_ASSETS, "test_denied.csv").status_code == expected
        assert client.post("/api/imports/1/validate", json={"mapping": {}}).status_code == expected
        body = {"expected_rows_accepted": 1, "confirm_permission": True}
        assert client.post("/api/imports/1/commit", json=body).status_code == expected
        assert client.post("/api/imports/1/rollback").status_code == expected
        assert client.post("/api/imports/1/cancel").status_code == expected
    fields = admin.get("/api/imports/fields")
    assert fields.status_code == 200 and set(fields.json()["data_types"]) == {"assets", "readings", "events"}
    assert _count(ImportBatch, ImportBatch.source_name == "test_denied.csv") == 0


def test_upload_rejections(admin, monkeypatch):
    before = _count(ImportBatch, ImportBatch.source_name.like("test\\_%", escape="\\"))
    assert upload(admin, "assets", GOOD_ASSETS, "test_wrong.txt").status_code == 400
    assert upload(admin, "assets", "", "test_empty.csv").status_code == 400
    assert upload(admin, "assets", "a,b\n1,\x002", "test_binary.csv").status_code == 400
    assert upload(admin, "assets", "asset_code,asset_code\nA,B", "test_dup_header.csv").status_code == 400
    assert upload(admin, "assets", "asset_code,,x\n1,2,3", "test_blank_header.csv").status_code == 400
    assert upload(admin, "toasters", GOOD_ASSETS, "test_type.csv").status_code == 422
    monkeypatch.setattr(importer, "MAX_FILE_BYTES", 50)
    assert upload(admin, "assets", GOOD_ASSETS, "test_big.csv").status_code == 413
    assert list(importer.UPLOAD_DIR.glob("tmp_*")) == []
    assert _count(ImportBatch, ImportBatch.source_name.like("test\\_%", escape="\\")) == before


def test_safe_name_never_returns_a_path():
    assert importer.safe_name("../../etc/test_x.csv") == "test_x.csv"
    assert importer.safe_name("C:\\data\\hospital\\test_y.csv") == "test_y.csv"
    assert importer.safe_name("test_\x00z.csv") == "test_z.csv"
    assert importer.safe_name(None) == "upload.csv"


def test_mapping_suggestions_and_mapping_errors(admin):
    text = (
        "Asset ID,Name,Type,Department,Year Installed,Criticality Level,Service Interval,Patient Name\n"
        "TESTIMP-M1,Mapped,Ventilator,ICU,2020,3,90,Should Not Be Stored"
    )
    up = upload(admin, "assets", text, "test_mapping.csv")
    assert up.status_code == 201, up.text
    j = up.json()
    bid = j["batch"]["id"]
    assert j["batch"]["status"] == "pending"
    assert j["suggested_mapping"] == {
        "asset_code": "Asset ID", "asset_name": "Name", "asset_type": "Type", "area": "Department",
        "install_year": "Year Installed", "criticality": "Criticality Level",
        "service_interval_days": "Service Interval",
    }
    assert j["missing_required_fields"] == []
    assert j["preview_rows"][0][0] == "TESTIMP-M1"
    good = j["suggested_mapping"]

    def validate(mapping):
        return admin.post(f"/api/imports/{bid}/validate", json={"mapping": mapping})

    assert validate({k: c for k, c in good.items() if k != "area"}).status_code == 422
    assert validate({**good, "nonsense_field": "Name"}).status_code == 422
    assert validate({**good, "area": "No Such Column"}).status_code == 422
    assert validate({**good, "area": "Name"}).status_code == 422  # one column cannot fill two fields
    ok = validate(good)
    assert ok.status_code == 200 and ok.json()["report"]["rows_accepted"] == 1
    assert any("Patient Name" in w for w in ok.json()["report"]["warnings"])

    assert admin.post(f"/api/imports/{bid}/cancel").status_code == 200
    assert not importer.paths(bid)[0].exists() and not importer.paths(bid)[1].exists()
    assert validate(good).status_code == 409


def test_asset_validation_report_and_commit_rules(admin):
    text = "\n".join(
        [
            ASSET_HEADER + ",patient_name",
            "TESTIMP-B1,Good Asset,Ventilator,ICU,2021,3,90,Model-A,SN-B1,x",
            "TESTIMP-B1,Same Code Again,Ventilator,ICU,2021,3,90,Model-A,SN-B1b,x",
            "TESTIMP-B2,Bad Criticality,Ventilator,ICU,2021,7,90,Model-A,SN-B2,x",
            "TESTIMP-B3,Bad Type,Toaster,ICU,2021,2,90,Model-A,SN-B3,x",
            "VENT-01,Existing Code,Ventilator,ICU,2021,2,90,Model-A,SN-B4,x",
            "TESTIMP-B5,No Area,Ventilator,,2021,2,90,Model-A,SN-B5,x",
        ]
    )
    up = upload(admin, "assets", text, "test_assets_report.csv")
    assert up.status_code == 201, up.text
    bid = up.json()["batch"]["id"]
    commit_url = f"/api/imports/{bid}/commit"

    early = admin.post(commit_url, json={"expected_rows_accepted": 1, "confirm_permission": True})
    assert early.status_code == 409  # not validated yet

    v = admin.post(f"/api/imports/{bid}/validate", json={"mapping": up.json()["suggested_mapping"]})
    assert v.status_code == 200
    rep = v.json()["report"]
    assert rep["rows_received"] == 6 and rep["rows_accepted"] == 1 and rep["rows_rejected"] == 5
    assert rep["rows_received"] == rep["rows_accepted"] + rep["rows_rejected"]
    assert {e["row"] for e in rep["examples"]} == {3, 4, 5, 6, 7}
    reasons = " | ".join(rep["problems_by_reason"])
    for expected in ("duplicate of an earlier row", "criticality", "asset_type", "already exists", "area"):
        assert expected in reasons
    assert any("patient_name" in w for w in rep["warnings"])

    body = {"expected_rows_accepted": 1, "accept_rejected_rows": True, "confirm_permission": True}
    assert admin.post(commit_url, json={**body, "confirm_permission": False}).status_code == 400
    assert admin.post(commit_url, json={**body, "expected_rows_accepted": 2}).status_code == 409
    assert admin.post(commit_url, json={**body, "accept_rejected_rows": False}).status_code == 409
    assert admin.get(f"/api/imports/{bid}").json()["status"] == "validated"

    ok = admin.post(commit_url, json=body)
    assert ok.status_code == 200, ok.text
    j = ok.json()
    assert j["batch"]["status"] == "imported" and j["rows_imported"] == 1
    assert j["batch"]["rows_accepted"] == 1 and j["batch"]["rows_rejected"] == 5
    assert not importer.paths(bid)[0].exists() and not importer.paths(bid)[1].exists()

    from backend.app.db.session import SessionLocal

    with SessionLocal() as db:
        a = db.scalar(select(Asset).where(Asset.asset_code == "TESTIMP-B1"))
        assert a.data_source == "imported" and a.batch_id == bid and a.criticality_label == "High"
    assert _count(Asset, Asset.asset_code.in_(["TESTIMP-B2", "TESTIMP-B3", "TESTIMP-B5"])) == 0
    assert _count(Asset, Asset.data_source == "simulated") == 12
    assert admin.post(commit_url, json=body).status_code == 409  # cannot import twice


def test_readings_import(admin, imported_assets):
    good_rows = [
        "TESTIMP-A1,2026-01-01,10,1000,5,50,2,0,40",
        "TESTIMP-A1,2026-01-02,10.5,1010.5,6,51,2.1,1,41",
        "TESTIMP-A2,2026-01-01,24,5000,10,30,0.5,2,50",
    ]
    text = "\n".join(
        [
            READING_HEADER,
            good_rows[0],
            good_rows[1],
            "TESTIMP-A1,2026-01-02,11,1011,6,51,2.1,1,41",
            "TESTIMP-A1,2026-01-03,30,1020,7,52,2.2,0,42",
            "TESTIMP-A1,2026-13-01,10,1030,8,52,2.2,0,42",
            "VENT-01,2026-01-01,10,1000,5,50,2,0,40",
            "NOPE-1,2026-01-01,10,1000,5,50,2,0,40",
            good_rows[2],
            "TESTIMP-A2,2026-01-02,abc,5010,11,30,0.5,2,50",
        ]
    )
    simulated_before = _count(DailyReading, DailyReading.data_source == "simulated")
    bid, rep, commit = run_import(admin, "readings", text, "test_readings.csv", accept=True)
    assert rep["rows_received"] == 9 and rep["rows_accepted"] == 3 and rep["rows_rejected"] == 6
    reasons = " | ".join(rep["problems_by_reason"])
    for expected in (
        "duplicate of an earlier row", "usage_hours_today: outside", "reading_date: not a real calendar date",
        "not an imported asset", "unknown asset code", "not a number",
    ):
        assert expected in reasons
    assert commit.status_code == 200, commit.text
    assert _count(DailyReading, DailyReading.batch_id == bid, DailyReading.data_source == "imported") == 3
    assert _count(DailyReading, DailyReading.data_source == "simulated") == simulated_before

    again = "\n".join([READING_HEADER] + good_rows)
    up = upload(admin, "readings", again, "test_readings_again.csv").json()
    v = admin.post(f"/api/imports/{up['batch']['id']}/validate", json={"mapping": up["suggested_mapping"]}).json()
    assert v["report"]["rows_accepted"] == 0 and v["report"]["rows_rejected"] == 3 and v["can_commit"] is False
    assert "already exists in the database" in " | ".join(v["report"]["problems_by_reason"])
    nothing = admin.post(
        f"/api/imports/{up['batch']['id']}/commit",
        json={"expected_rows_accepted": 1, "confirm_permission": True},
    )
    assert nothing.status_code == 400
    assert admin.post(f"/api/imports/{up['batch']['id']}/cancel").status_code == 200


def test_events_import_and_integration(admin, imported_assets):
    text = "\n".join(
        [
            EVENT_HEADER,
            "TESTIMP-A1,2026-01-05,preventive_service,Filter changed",
            "TESTIMP-A1,2026-01-20,failure,",
            "TESTIMP-A1,2026-01-20,Failure,duplicate",
            "TESTIMP-A1,2026-01-21,explosion,",
            "VENT-01,2026-01-21,failure,",
        ]
    )
    bid, rep, commit = run_import(admin, "events", text, "test_events.csv", accept=True)
    assert rep["rows_received"] == 5 and rep["rows_accepted"] == 2 and rep["rows_rejected"] == 3
    reasons = " | ".join(rep["problems_by_reason"])
    for expected in ("duplicate of an earlier row", "event_type: must be one of", "not an imported asset"):
        assert expected in reasons
    assert commit.status_code == 200, commit.text

    hist = admin.get("/api/assets/TESTIMP-A1/history?days=1100").json()
    assert {m["type"] for m in hist["markers"]} == {"preventive_service", "failure"}
    assert hist["points"] == []

    items = admin.get("/api/assets?date=2026-07-10").json()["items"]
    mine = next(i for i in items if i["asset_code"] == "TESTIMP-A1")
    assert mine["data_source"] == "imported" and mine["risk_probability"] is None

    queue = admin.get("/api/queue?date=2026-07-10").json()
    assert queue["count"] == 12  # imported assets are not scored, so they are not ranked
    assert {"TESTIMP-A1", "TESTIMP-A2"} <= set(queue["unscored_assets"])


def test_rollback_rules(admin):
    assets_text = ASSET_HEADER + "\ntestimp-c1,Rollback Asset,Generator,Facility / Plant Room,2018,3,90,,"
    a_id, rep, commit = run_import(admin, "assets", assets_text, "test_rb_assets.csv")
    assert commit.status_code == 200, commit.text
    readings_text = "\n".join(
        [READING_HEADER, "TESTIMP-C1,2026-02-01,1.5,900,20,70,3,0,45", "TESTIMP-C1,2026-02-02,1.0,901,21,70,3,0,45"]
    )
    r_id, rep, commit = run_import(admin, "readings", readings_text, "test_rb_readings.csv")
    assert commit.status_code == 200 and rep["rows_accepted"] == 2

    blocked = admin.post(f"/api/imports/{a_id}/rollback")
    assert blocked.status_code == 409 and "daily_readings" in blocked.json()["detail"]
    assert _count(Asset, Asset.asset_code == "TESTIMP-C1") == 1

    rb = admin.post(f"/api/imports/{r_id}/rollback")
    assert rb.status_code == 200 and rb.json()["rows_deleted"] == 2
    assert rb.json()["batch"]["status"] == "rolled_back"
    assert _count(DailyReading, DailyReading.batch_id == r_id) == 0
    assert admin.post(f"/api/imports/{r_id}/rollback").status_code == 409

    rb = admin.post(f"/api/imports/{a_id}/rollback")
    assert rb.status_code == 200 and rb.json()["rows_deleted"] == 1
    assert _count(Asset, Asset.asset_code == "TESTIMP-C1") == 0
    assert _count(Asset, Asset.data_source == "simulated") == 12

    pending = upload(admin, "assets", GOOD_ASSETS.replace("testimp", "testimq").replace("TESTIMP", "TESTIMQ"), "test_pending.csv")
    pid = pending.json()["batch"]["id"]
    assert admin.post(f"/api/imports/{pid}/rollback").status_code == 409
    assert admin.post(f"/api/imports/{pid}/cancel").status_code == 200


def test_audit_trail(admin):
    me = admin.get("/api/auth/me").json()["id"]
    logs = admin.get("/api/audit-logs?limit=500").json()
    mine = [x for x in logs if x["entity"] == "import_batch" and x["user_id"] == me]
    actions = {x["action"] for x in mine}
    assert {"import_uploaded", "import_validated", "import_committed", "import_rolled_back", "import_cancelled"} <= actions
    dump = str(logs)
    assert "Test Ventilator A" not in dump and "Should Not Be Stored" not in dump
