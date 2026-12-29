"""
Checks for Stage G (authentication, roles, audit). Needs PostgreSQL, the seeded data and a strong SECRET_KEY.
Run from the project root:  python -m pytest tests -v
"""

import json

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from backend.app.core import security
from backend.app.main import app
from backend.app.models.tables import AuditLog, MaintenanceSchedule


def _login(client, username, password):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def _headers(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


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


def test_password_hashing():
    h = security.hash_password("CorrectHorse9")
    assert h != "CorrectHorse9" and h.startswith("$2")
    assert security.verify_password("CorrectHorse9", h)
    assert not security.verify_password("wrong-pass-9", h)
    assert not security.verify_password("x" * 100, h)
    with pytest.raises(ValueError):
        security.hash_password("x" * 73)


@pytest.mark.parametrize("password", ["short1A", "onlyletterspassword", "12345678901234", "a1" * 40])
def test_password_policy_rejects_weak_passwords(password):
    with pytest.raises(ValueError):
        security.validate_password(password, "someone")


def test_password_policy_rejects_username_and_accepts_good():
    with pytest.raises(ValueError):
        security.validate_password("Samename12", "samename12")
    assert security.validate_password("GoodPass12345", "someone")


def test_token_roundtrip_expiry_and_tampering(test_users):
    token = security.create_access_token(42)
    assert security.decode_access_token(token) == 42
    with pytest.raises(jwt.InvalidTokenError):
        security.decode_access_token(security.create_access_token(42, minutes=-1))
    with pytest.raises(jwt.InvalidTokenError):
        security.decode_access_token(token[:-3] + ("AAA" if not token.endswith("AAA") else "BBB"))
    foreign = jwt.encode({"sub": "42", "exp": 9999999999}, "x" * 40, algorithm="HS256")
    with pytest.raises(jwt.InvalidTokenError):
        security.decode_access_token(foreign)
    unsigned = jwt.encode({"sub": "42", "exp": 9999999999}, None, algorithm="none")
    with pytest.raises(jwt.InvalidTokenError):
        security.decode_access_token(unsigned)


def test_weak_secret_key_is_refused(monkeypatch):
    class Weak:
        secret_key = "change-me"
        access_token_minutes = 60

    monkeypatch.setattr(security, "get_settings", lambda: Weak())
    with pytest.raises(security.AuthNotConfigured):
        security.create_access_token(1)


def test_protected_routes_need_login(anon):
    for method, path in [
        ("GET", "/api/dates"), ("GET", "/api/dashboard"), ("GET", "/api/assets"),
        ("GET", "/api/assets/GEN-01/history"), ("GET", "/api/alerts"), ("GET", "/api/queue"),
        ("GET", "/api/schedules"), ("POST", "/api/schedules"), ("PATCH", "/api/schedules/1"),
        ("GET", "/api/auth/me"), ("GET", "/api/users"), ("GET", "/api/audit-logs"),
    ]:
        r = anon.request(method, path, json={} if method != "GET" else None)
        assert r.status_code == 401, f"{method} {path} returned {r.status_code}"
    bad = anon.get("/api/queue", headers={"Authorization": "Bearer not-a-real-token"})
    assert bad.status_code == 401
    assert anon.get("/api/health").status_code == 200
    assert anon.get("/docs").status_code == 200


def test_login_success_and_failure(anon, test_users):
    ok = _login(anon, test_users["technician"], test_users["password"])
    assert ok.status_code == 200
    j = ok.json()
    assert j["token_type"] == "bearer" and j["user"]["role"] == "technician"
    assert "password" not in ok.text.lower() and "$2" not in ok.text

    wrong = _login(anon, test_users["technician"], "wrong-password-1")
    unknown = _login(anon, "test_nobody", "wrong-password-1")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["detail"] == unknown.json()["detail"]


def test_me_endpoint(tech):
    me = tech.get("/api/auth/me").json()
    assert me["username"] == "test_tech" and me["role"] == "technician" and me["is_active"] is True
    assert "password_hash" not in me


def test_role_rules(admin, tech):
    body = {"username": "test_blocked", "full_name": "X", "role": "technician", "password": "GoodPass12345"}
    assert tech.get("/api/users").status_code == 403
    assert tech.post("/api/users", json=body).status_code == 403
    assert tech.get("/api/audit-logs").status_code == 403
    assert tech.get("/api/queue?date=2026-12-25").status_code == 200
    users = admin.get("/api/users")
    assert users.status_code == 200 and admin.get("/api/audit-logs").status_code == 200
    assert all("password_hash" not in u and "password" not in u for u in users.json())


def test_admin_manages_users(admin, anon):
    pw = "GoodPass12345"
    base = {"username": "Test_New.User", "full_name": "New User", "role": "technician", "password": pw}
    r = admin.post("/api/users", json=base)
    assert r.status_code == 201, r.text
    u = r.json()
    assert u["username"] == "test_new.user" and u["is_active"] is True
    assert "password" not in r.text.lower() and "$2" not in r.text

    assert admin.post("/api/users", json=base).status_code == 409
    weak = admin.post("/api/users", json={**base, "username": "test_weak", "password": "abc12"})
    assert weak.status_code == 422 and "abc12" not in weak.text
    assert admin.post("/api/users", json={**base, "username": "test_role", "role": "superuser"}).status_code == 422

    headers = _headers(_login(anon, "test_new.user", pw))
    assert anon.get("/api/auth/me", headers=headers).status_code == 200

    uid = u["id"]
    assert admin.patch(f"/api/users/{uid}", json={"is_active": False}).status_code == 200
    assert anon.get("/api/auth/me", headers=headers).status_code == 401  # old token dies at once
    assert _login(anon, "test_new.user", pw).status_code == 401
    assert admin.patch(f"/api/users/{uid}", json={"is_active": True}).status_code == 200
    assert _login(anon, "test_new.user", pw).status_code == 200

    assert admin.patch(f"/api/users/{uid}", json={"new_password": "AnotherGood123"}).status_code == 200
    assert _login(anon, "test_new.user", pw).status_code == 401
    assert _login(anon, "test_new.user", "AnotherGood123").status_code == 200

    me_id = admin.get("/api/auth/me").json()["id"]
    assert admin.patch(f"/api/users/{me_id}", json={"is_active": False}).status_code == 400
    assert admin.patch(f"/api/users/{me_id}", json={"role": "technician"}).status_code == 400
    assert admin.patch(f"/api/users/{uid}", json={}).status_code == 422
    assert admin.patch("/api/users/999999", json={"full_name": "X"}).status_code == 404


def test_user_changes_own_password(admin, anon):
    old, new = "OldPass123456", "NewPass1234567"
    body = {"username": "test_changepw", "full_name": "Change Pw", "role": "technician", "password": old}
    assert admin.post("/api/users", json=body).status_code == 201
    h = _headers(_login(anon, "test_changepw", old))
    url = "/api/auth/change-password"
    assert anon.post(url, headers=h, json={"current_password": "wrong", "new_password": new}).status_code == 400
    assert anon.post(url, headers=h, json={"current_password": old, "new_password": "short"}).status_code == 422
    assert anon.post(url, headers=h, json={"current_password": old, "new_password": new}).status_code == 204
    assert _login(anon, "test_changepw", old).status_code == 401
    assert _login(anon, "test_changepw", new).status_code == 200


def test_repeated_failures_lock_the_account(admin, anon):
    pw = "LockedPass12345"
    body = {"username": "test_locked", "full_name": "Locked", "role": "technician", "password": pw}
    assert admin.post("/api/users", json=body).status_code == 201
    for _ in range(5):
        assert _login(anon, "test_locked", "wrong-password-1").status_code == 401
    assert _login(anon, "test_locked", pw).status_code == 429


def test_actions_are_audited_with_the_user(admin, tech, anon, test_users):
    from backend.app.db.session import SessionLocal

    _login(anon, test_users["technician"], "wrong-password-1")  # one failed login, below the lockout limit
    r = tech.post("/api/schedules", json={"asset_code": "UPS-02", "inspection_date": "2026-07-15", "notes": "audit test"})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    try:
        tech_id = tech.get("/api/auth/me").json()["id"]
        with SessionLocal() as db:
            assert db.get(MaintenanceSchedule, sid).created_by == tech_id
            row = db.scalars(
                select(AuditLog).where(AuditLog.entity == "maintenance_schedule", AuditLog.entity_id == str(sid))
            ).one()
            assert row.user_id == tech_id and row.action == "schedule_created"
        logs = admin.get("/api/audit-logs?limit=500").json()
        assert {"login_success", "schedule_created"} <= {x["action"] for x in logs}
        dump = json.dumps(logs)
        assert test_users["password"] not in dump and "$2b$" not in dump
        failed = admin.get("/api/audit-logs?action=login_failed&limit=500").json()
        assert failed and all(x["action"] == "login_failed" for x in failed)
    finally:
        with SessionLocal() as db:
            db.execute(delete(AuditLog).where(AuditLog.entity == "maintenance_schedule", AuditLog.entity_id == str(sid)))
            db.execute(delete(MaintenanceSchedule).where(MaintenanceSchedule.id == sid))
            db.commit()
