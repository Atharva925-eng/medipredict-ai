"""Shared test helpers: temporary users whose names start with 'test_' (removed after the run)."""

import secrets

import pytest
from sqlalchemy import delete, select, update

LIKE_TEST = "test\\_%"


def _cleanup(db):
    from backend.app.models.tables import AuditLog, ImportBatch, MaintenanceSchedule, User

    ids = list(db.scalars(select(User.id).where(User.username.like(LIKE_TEST, escape="\\"))))
    db.execute(delete(AuditLog).where(AuditLog.details["username"].astext.like(LIKE_TEST, escape="\\")))
    if ids:
        db.execute(delete(AuditLog).where(AuditLog.user_id.in_(ids)))
        db.execute(update(MaintenanceSchedule).where(MaintenanceSchedule.created_by.in_(ids)).values(created_by=None))
        db.execute(update(ImportBatch).where(ImportBatch.created_by.in_(ids)).values(created_by=None))
        db.execute(delete(User).where(User.id.in_(ids)))
    db.commit()


@pytest.fixture(scope="session")
def test_users():
    try:
        from backend.app.db.session import SessionLocal, engine

        with engine.connect():
            pass
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Database not available: {type(exc).__name__}")

    from backend.app.core.security import AuthNotConfigured, ensure_auth_configured
    from backend.app.services.users import create_user

    try:
        ensure_auth_configured()
    except AuthNotConfigured as exc:
        pytest.fail(str(exc))

    password = "Tp" + secrets.token_urlsafe(14) + "9"
    with SessionLocal() as db:
        _cleanup(db)
        create_user(db, "test_admin", "Test Administrator", "administrator", password)
        create_user(db, "test_tech", "Test Technician", "technician", password)
        db.commit()
    yield {"password": password, "admin": "test_admin", "technician": "test_tech"}
    with SessionLocal() as db:
        _cleanup(db)


@pytest.fixture(scope="session")
def login():
    def _login(client, username, password):
        r = client.post("/api/auth/login", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _login
