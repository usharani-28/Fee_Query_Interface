"""Authentication, registration, role separation, token revocation and rate-limit tests."""
from __future__ import annotations

from backend.config import Config
from backend.database.db_connection import db
from backend.database.models import StudentRoster, User
from tests.support import ADMIN_PASSWORD


def test_student_self_registration_requires_matching_roster(client, helpers, base):
    admin_token = base["admin_token"]
    helpers.add_roster(
        client, admin_token, roll_number="2400030004", full_name="Kiran Rao", email="kiran.roster@test.local",
        department="CSE", academic_year="2026-2027", year_of_study=1, semester=1,
    )
    payload = {
        "full_name": "Kiran Rao", "roll_number": "2400030004", "email": "kiran@test.local",
        "password": "KiranPass123!", "department": "CSE", "academic_year": "2026-2027",
        "year_of_study": 1, "semester": 1, "phone": "9876500040",
    }

    # Unknown roll number -> not on the institutional roster.
    unknown = client.post("/api/auth/register", json={**payload, "roll_number": "9999999999"})
    assert unknown.status_code == 403
    assert unknown.get_json()["error"]["code"] == "ROSTER_NOT_FOUND"

    # Every roster attribute must match (department / year / semester / academic year).
    for field, wrong in (("department", "ECE"), ("year_of_study", 2), ("semester", 2),
                         ("academic_year", "2025-2026")):
        resp = client.post("/api/auth/register", json={**payload, field: wrong})
        assert resp.status_code == 403, field
        assert resp.get_json()["error"]["code"] == "ROSTER_MISMATCH", field

    # Matching details -> account created with a student role and a signed token.
    ok = client.post("/api/auth/register", json=payload)
    assert ok.status_code == 201, ok.get_json()
    data = ok.get_json()["data"]
    assert data["token_type"] == "Bearer" and data["token"]
    assert data["user"]["role"] == "student"
    assert data["user"]["email"] == "kiran@test.local"
    assert data["user"]["student_profile"]["roll_number"] == "2400030004"
    assert data["user"]["student_profile"]["department"] == "CSE"

    # Password must be hashed (never stored in plaintext) and roster marked registered.
    with client.application.app_context():
        user = db.session.query(User).filter_by(email="kiran@test.local").one()
        assert user.password_hash != "KiranPass123!"
        assert "KiranPass123!" not in user.password_hash
        roster = db.session.query(StudentRoster).filter_by(roll_number="2400030004").one()
        assert roster.is_registered is True

    # Same roster entry cannot register twice.
    duplicate = client.post("/api/auth/register", json={**payload, "email": "kiran2@test.local"})
    assert duplicate.status_code == 409

    # Newly registered student can log in and call student endpoints.
    logged = client.post("/api/auth/login", json={"email": "kiran@test.local", "password": "KiranPass123!"})
    assert logged.status_code == 200
    token = logged.get_json()["data"]["token"]
    dash = client.get("/api/student/dashboard", headers=helpers.bearer(token))
    assert dash.status_code == 200
    assert dash.get_json()["data"]["summary"]["has_fee_structure"] is False


def test_weak_password_and_missing_fields_are_rejected(client, base):
    payload = {
        "full_name": "Weak Password", "roll_number": "2300030001", "email": "weak@test.local",
        "password": "short", "department": "CSE", "academic_year": "2026-2027",
        "year_of_study": 1, "semester": 1,
    }
    weak = client.post("/api/auth/register", json=payload)
    assert weak.status_code == 422
    assert weak.get_json()["success"] is False
    missing = client.post("/api/auth/register", json={"email": "x@test.local"})
    assert missing.status_code == 422


def test_admin_not_publicly_registerable_and_role_separation(client, helpers, base):
    # There is no public admin registration route.
    assert client.post("/api/admin/register", json={}).status_code in (404, 405)
    assert client.post("/api/auth/admin/register", json={}).status_code == 404
    # Admin cannot self-register through the student endpoint.
    resp = client.post("/api/auth/register", json={
        "full_name": "Fake Admin", "roll_number": "2300030001", "email": "eviladmin@test.local",
        "password": "EvilPass123!", "department": "CSE", "academic_year": "2026-2027",
        "year_of_study": 1, "semester": 1,
    })
    assert resp.status_code == 409  # roster already registered; never becomes an admin
    with client.application.app_context():
        assert db.session.query(User).filter_by(email="eviladmin@test.local").first() is None

    # Admin login works only on the admin login endpoint.
    admin_login = client.post("/api/admin/login", json={"email": base["admin"]["email"], "password": ADMIN_PASSWORD})
    assert admin_login.status_code == 200
    assert admin_login.get_json()["data"]["user"]["role"] == "admin"
    wrong_student_login = client.post("/api/auth/login", json={"email": base["admin"]["email"], "password": ADMIN_PASSWORD})
    assert wrong_student_login.status_code == 401
    wrong_parent_login = client.post("/api/parent/login", json={"login_id": base["admin"]["email"], "password": ADMIN_PASSWORD})
    assert wrong_parent_login.status_code == 401

    # Wrong portal for real roles is rejected without leaking valid credentials.
    student_on_admin = client.post("/api/admin/login", json={"email": base["students"]["ananya"]["email"], "password": base["passwords"]["student"]})
    assert student_on_admin.status_code == 401
    parent_on_student = client.post("/api/auth/login", json={"email": "parent@2300030001", "password": base["passwords"]["parent"]})
    assert parent_on_student.status_code == 401

    # Tokens are bound to their role.
    student_token = base["tokens"]["ananya"]
    parent_token = base["tokens"]["parent1"]
    admin_token = base["admin_token"]
    assert client.get("/api/admin/dashboard", headers=helpers.bearer(student_token)).status_code == 403
    assert client.get("/api/admin/dashboard", headers=helpers.bearer(parent_token)).status_code == 403
    assert client.get("/api/student/dashboard", headers=helpers.bearer(parent_token)).status_code == 403
    assert client.get("/api/student/dashboard", headers=helpers.bearer(admin_token)).status_code == 403
    assert client.get("/api/parent/students", headers=helpers.bearer(student_token)).status_code == 403
    assert client.get("/api/parent/students", headers=helpers.bearer(admin_token)).status_code == 403
    assert client.get("/api/admin/dashboard", headers=helpers.bearer(admin_token)).status_code == 200
    assert client.get("/api/student/dashboard", headers=helpers.bearer(student_token)).status_code == 200
    assert client.get("/api/parent/students", headers=helpers.bearer(parent_token)).status_code == 200


def test_missing_malformed_and_tampered_tokens(client, helpers, base):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401
    token = base["tokens"]["ananya"]
    tampered = token[:-3] + ("abc" if not token.endswith("abc") else "xyz")
    assert client.get("/api/auth/me", headers=helpers.bearer(tampered)).status_code == 401
    assert client.get("/api/student/dashboard", headers={"Authorization": token}).status_code == 401


def test_logout_revokes_all_tokens_for_account(client, helpers, base):
    token1 = helpers.login_token(client, "/api/auth/login", base["students"]["ananya"]["email"], base["passwords"]["student"])
    token2 = helpers.login_token(client, "/api/auth/login", base["students"]["ananya"]["email"], base["passwords"]["student"])
    assert client.get("/api/auth/me", headers=helpers.bearer(token1)).status_code == 200
    assert client.get("/api/auth/me", headers=helpers.bearer(token2)).status_code == 200

    out = client.post("/api/auth/logout", headers=helpers.bearer(token1))
    assert out.status_code == 200
    # token_version bump invalidates every token issued before logout, not just the caller's.
    for stale in (token1, token2, base["tokens"]["ananya"]):
        assert client.get("/api/auth/me", headers=helpers.bearer(stale)).status_code == 401

    fresh = helpers.login_token(client, "/api/auth/login", base["students"]["ananya"]["email"], base["passwords"]["student"])
    assert client.get("/api/auth/me", headers=helpers.bearer(fresh)).status_code == 200


def test_password_change_requires_current_and_revokes_old_tokens(client, helpers, base):
    token = helpers.login_token(client, "/api/auth/login", base["students"]["ananya"]["email"], base["passwords"]["student"])
    other = helpers.login_token(client, "/api/auth/login", base["students"]["ananya"]["email"], base["passwords"]["student"])

    wrong = client.post("/api/auth/me/password", json={"current_password": "WrongPass123!", "new_password": "NewStudent123!"},
                        headers=helpers.bearer(token))
    assert wrong.status_code == 400
    reused = client.post("/api/auth/me/password", json={"current_password": base["passwords"]["student"],
                                                        "new_password": base["passwords"]["student"]},
                         headers=helpers.bearer(token))
    assert reused.status_code == 422

    changed = client.post("/api/auth/me/password", json={"current_password": base["passwords"]["student"],
                                                         "new_password": "NewStudent123!"},
                          headers=helpers.bearer(token))
    assert changed.status_code == 200, changed.get_json()
    data = changed.get_json()["data"]
    assert data["token"] and data["token"] != token
    # Old tokens (both sessions) are revoked; the fresh token from the response works.
    assert client.get("/api/auth/me", headers=helpers.bearer(token)).status_code == 401
    assert client.get("/api/auth/me", headers=helpers.bearer(other)).status_code == 401
    assert client.get("/api/auth/me", headers=helpers.bearer(data["token"])).status_code == 200
    # Old password no longer works; new one does.
    assert client.post("/api/auth/login", json={"email": base["students"]["ananya"]["email"],
                                                "password": base["passwords"]["student"]}).status_code == 401
    assert client.post("/api/auth/login", json={"email": base["students"]["ananya"]["email"],
                                                "password": "NewStudent123!"}).status_code == 200


def test_deactivated_account_is_blocked_and_existing_tokens_rejected(client, helpers, base):
    student_id = base["students"]["rohan"]["id"]
    token = base["tokens"]["rohan"]
    resp = client.put(f"/api/admin/students/{student_id}", json={"is_active": False},
                      headers=helpers.bearer(base["admin_token"]))
    assert resp.status_code == 200
    # Existing token is rejected once the account is deactivated.
    assert client.get("/api/student/dashboard", headers=helpers.bearer(token)).status_code == 403
    blocked = client.post("/api/auth/login", json={"email": base["students"]["rohan"]["email"],
                                                   "password": base["passwords"]["student"]})
    assert blocked.status_code == 403
    assert blocked.get_json()["error"]["code"] == "ACCOUNT_INACTIVE"


def test_rate_limiter_blocks_repeated_login_attempts(client, base, monkeypatch):
    monkeypatch.setitem(client.application.config, "RATE_LIMIT_ENABLED", True)
    statuses = []
    for _ in range(17):
        resp = client.post("/api/auth/login", json={"email": "nobody@test.local", "password": "WrongPass123!"})
        statuses.append(resp.status_code)
    assert 429 in statuses
    assert all(s == 401 for s in statuses[:15])
    assert statuses[15] == 429 and statuses[16] == 429
    blocked = client.post("/api/auth/login", json={"email": "nobody@test.local", "password": "WrongPass123!"})
    assert blocked.status_code == 429
    assert blocked.get_json()["error"]["code"] == "RATE_LIMITED"


def test_sql_injection_style_credentials_are_rejected(client):
    for identifier in ("' OR '1'='1", "admin@test.local' --", "admin@test.local; DROP TABLE users; --"):
        resp = client.post("/api/auth/login", json={"email": identifier, "password": "' OR '1'='1"})
        assert resp.status_code in (401, 422)
    assert client.get("/api/health").status_code == 200
