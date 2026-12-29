"""Parent access-control, multi-child ownership, invitation and receipt-isolation tests."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from backend.database.db_connection import db
from backend.database.models import ParentInvitation, ParentProfile, User
from tests.support import PARENT_PASSWORD, STUDENT_PASSWORD


def test_parent_sees_only_linked_children_and_selects_child(client, helpers, base):
    p1 = helpers.bearer(base["tokens"]["parent1"])
    students = client.get("/api/parent/students", headers=p1)
    assert students.status_code == 200
    data = students.get_json()["data"]
    rolls = [s["roll_number"] for s in data["students"]]
    assert rolls == ["2300030001", "2300030002"]  # Ananya + Rohan, never Priya
    assert data["total"] == 2
    assert all(s["roll_number"] != "2300030003" for s in data["students"])

    # Multi-child parent without a selection gets a prompt, never mixed records.
    dash = client.get("/api/parent/dashboard", headers=p1)
    assert dash.status_code == 200
    d = dash.get_json()["data"]
    assert d["needs_student_selection"] is True
    assert d["summary"] is None

    # `/fees` and `/payments` without a selection return 400 STUDENT_SELECTION_REQUIRED.
    for path in ("/api/parent/fees", "/api/parent/payments"):
        resp = client.get(path, headers=p1)
        assert resp.status_code == 400
        assert resp.get_json()["error"]["code"] == "STUDENT_SELECTION_REQUIRED"

    # Selecting each child returns only that child's figures.
    ananya_id = base["students"]["ananya"]["id"]
    rohan_id = base["students"]["rohan"]["id"]
    d_ananya = client.get(f"/api/parent/dashboard?student_id={ananya_id}", headers=p1).get_json()["data"]
    assert d_ananya["selected_student_id"] == ananya_id
    assert d_ananya["student"]["roll_number"] == "2300030001"
    assert d_ananya["summary"]["total_fee"] == 90000
    assert d_ananya["summary"]["total_paid"] == 20000
    assert d_ananya["summary"]["outstanding"] == 70000
    assert d_ananya["summary"]["payments_count"] == 1

    d_rohan = client.get(f"/api/parent/dashboard?student_id={rohan_id}", headers=p1).get_json()["data"]
    assert d_rohan["selected_student_id"] == rohan_id
    assert d_rohan["student"]["roll_number"] == "2300030002"
    assert d_rohan["summary"]["total_fee"] == 60000
    assert d_rohan["summary"]["total_paid"] == 0
    assert d_rohan["summary"]["outstanding"] == 60000
    assert d_rohan["summary"]["payments_count"] == 0

    fees = client.get(f"/api/parent/fees?student_id={rohan_id}", headers=p1).get_json()["data"]
    assert [s["roll_number"] for s in (fees["students"])] == ["2300030001", "2300030002"]
    assert fees["student"]["id"] == rohan_id
    assert len(fees["fee_structures"]) == 1

    # Single-child parent resolves automatically without student_id.
    p2 = helpers.bearer(base["tokens"]["parent2"])
    dash2 = client.get("/api/parent/dashboard", headers=p2).get_json()["data"]
    assert dash2["needs_student_selection"] is False
    assert dash2["student"]["roll_number"] == "2300030003"
    assert dash2["summary"]["total_fee"] == 55000
    assert dash2["summary"]["outstanding"] == 55000


def test_parent_cannot_access_unlinked_student_records(client, helpers, base):
    p1 = helpers.bearer(base["tokens"]["parent1"])
    p2 = helpers.bearer(base["tokens"]["parent2"])
    priya_id = base["students"]["priya"]["id"]
    ananya_id = base["students"]["ananya"]["id"]

    # P1 -> Priya (not linked): every child-scoped parent endpoint rejects with 403.
    for path in (
        f"/api/parent/dashboard?student_id={priya_id}",
        f"/api/parent/fees?student_id={priya_id}",
        f"/api/parent/payments?student_id={priya_id}",
        f"/api/parent/students/{priya_id}",
        f"/api/parent/chat/sessions?student_id={priya_id}",
        f"/api/parent/chat/history?student_id={priya_id}",
        f"/api/parent/chat/suggestions?student_id={priya_id}",
    ):
        resp = client.get(path, headers=p1)
        assert resp.status_code == 403, (path, resp.get_json())
        assert resp.get_json()["error"]["code"] == "STUDENT_ACCESS_DENIED"

    for path, payload in (
        ("/api/parent/chat", {"message": "How much fee is pending?", "student_id": priya_id}),
        ("/api/chat/message", {"message": "Show payment history", "student_id": priya_id}),
        ("/api/parent/chat/sessions", {"title": "Sneaky"}),
    ):
        url = path if "student_id" in payload else f"{path}?student_id={priya_id}"
        resp = client.post(url, json=payload, headers=p1)
        assert resp.status_code == 403, (path, resp.get_json())
        assert resp.get_json()["error"]["code"] == "STUDENT_ACCESS_DENIED"

    # P2 -> Ananya / Rohan (not linked).
    for sid in (ananya_id, base["students"]["rohan"]["id"]):
        for path in (f"/api/parent/dashboard?student_id={sid}", f"/api/parent/fees?student_id={sid}",
                     f"/api/parent/payments?student_id={sid}"):
            resp = client.get(path, headers=p2)
            assert resp.status_code == 403
            assert resp.get_json()["error"]["code"] == "STUDENT_ACCESS_DENIED"

    # Non-numeric student_id is a validation error, not a data leak.
    bad = client.get("/api/parent/dashboard?student_id=abc", headers=p1)
    assert bad.status_code == 422

    # Parent tokens cannot use student-only endpoints, and parent endpoints are parent-only.
    assert client.get("/api/student/dashboard", headers=p1).status_code == 403
    assert client.get("/api/admin/students", headers=p1).status_code == 403
    assert client.get("/api/student/payments", headers=p2).status_code == 403


def test_parent_receipt_and_student_receipt_isolation(client, helpers, base):
    p1 = helpers.bearer(base["tokens"]["parent1"])
    p2 = helpers.bearer(base["tokens"]["parent2"])
    receipt = base["ananya_receipt"]
    payment_id = base["ananya_payment"]["payment"]["id"]
    ananya_id = base["students"]["ananya"]["id"]

    # Linked parent can list and download the verified payment receipt.
    payments = client.get(f"/api/parent/payments?student_id={ananya_id}", headers=p1)
    assert payments.status_code == 200
    rows = payments.get_json()["data"]["payments"]
    assert len(rows) == 1
    assert rows[0]["id"] == payment_id
    assert rows[0]["status"] == "verified"
    assert rows[0]["payment_method"] == "upi"  # alias "gpay" normalized
    assert rows[0]["receipt"]["download_url"] == f"/api/parent/receipts/{receipt['id']}"
    assert payments.get_json()["data"]["online_gateway_enabled"] is False

    pdf = client.get(f"/api/parent/receipts/{receipt['id']}", headers=p1)
    assert pdf.status_code == 200
    assert pdf.mimetype == "application/pdf"
    assert pdf.data[:5] == b"%PDF-"
    assert "attachment" in pdf.headers.get("Content-Disposition", "")
    with client.application.app_context():
        from backend.database.models import FeeReceipt
        stored = db.session.get(FeeReceipt, receipt["id"])
        assert stored is not None and stored.file_path

    # Unlinked parent gets 404 (no existence disclosure) for the same receipt.
    hidden = client.get(f"/api/parent/receipts/{receipt['id']}", headers=p2)
    assert hidden.status_code == 404
    assert hidden.get_json()["error"]["code"] == "RECEIPT_NOT_FOUND"

    # Missing receipt id -> 404 as well.
    assert client.get("/api/parent/receipts/999999", headers=p1).status_code == 404

    # Student receipt ownership: Ananya can download; Rohan / Priya cannot.
    own = client.get(f"/api/student/receipts/{receipt['id']}", headers=helpers.bearer(base["tokens"]["ananya"]))
    assert own.status_code == 200 and own.data[:5] == b"%PDF-"
    own2 = client.get(f"/api/student/payments/{payment_id}/receipt", headers=helpers.bearer(base["tokens"]["ananya"]))
    assert own2.status_code == 200 and own2.data[:5] == b"%PDF-"
    for token_key in ("rohan", "priya"):
        other = helpers.bearer(base["tokens"][token_key])
        assert client.get(f"/api/student/receipts/{receipt['id']}", headers=other).status_code == 404
        assert client.get(f"/api/student/payments/{payment_id}/receipt", headers=other).status_code == 404


def test_parent_chat_sessions_are_owner_and_child_bound(client, helpers, base):
    p1 = helpers.bearer(base["tokens"]["parent1"])
    p2 = helpers.bearer(base["tokens"]["parent2"])
    ananya_id = base["students"]["ananya"]["id"]
    rohan_id = base["students"]["rohan"]["id"]
    priya_id = base["students"]["priya"]["id"]

    sent = client.post("/api/parent/chat", json={"message": "How much fee is pending?", "student_id": ananya_id},
                       headers=p1)
    assert sent.status_code == 200, sent.get_json()
    payload = sent.get_json()["data"]
    session_id = payload["session_id"]
    assert payload["records_used"] is True and payload["documents_used"] is False
    # Answer uses only Ananya's records, not Rohan's.
    assert "70,000" in payload["answer"]
    assert payload["sources"] and payload["sources"][0]["type"] == "records"
    assert payload["language"] == "en"

    # Session is listed for Ananya, not for Rohan.
    s_ananya = client.get(f"/api/parent/chat/sessions?student_id={ananya_id}", headers=p1).get_json()["data"]
    assert [s["id"] for s in s_ananya["sessions"]] == [session_id]
    s_rohan = client.get(f"/api/parent/chat/sessions?student_id={rohan_id}", headers=p1).get_json()["data"]
    assert s_rohan["sessions"] == []

    # Fetching a child-bound session under the other child's scope -> 404.
    wrong_child = client.get(f"/api/parent/chat/sessions/{session_id}?student_id={rohan_id}", headers=p1)
    assert wrong_child.status_code == 404
    assert wrong_child.get_json()["error"]["code"] == "CHAT_SESSION_NOT_FOUND"
    # Continuing that session for the other child is rejected too.
    cont_wrong = client.post("/api/parent/chat", json={"message": "Total fees?", "session_id": session_id,
                                                       "student_id": rohan_id}, headers=p1)
    assert cont_wrong.status_code == 404

    # Another parent cannot read, continue or delete P1's session.
    assert client.get(f"/api/chat/sessions/{session_id}?student_id={priya_id}", headers=p2).status_code == 404
    assert client.get(f"/api/parent/chat/sessions/{session_id}?student_id={priya_id}", headers=p2).status_code == 404
    assert client.post("/api/chat/message", json={"message": "Hi", "session_id": session_id, "student_id": priya_id},
                       headers=p2).status_code == 404
    assert client.delete(f"/api/parent/chat/sessions/{session_id}", headers=p2).status_code == 404

    # Owner can resume without repeating student_id (bound child is inferred) and rename/delete.
    resumed = client.post("/api/chat/message", json={"message": "What is my total fee?", "session_id": session_id},
                          headers=p1)
    assert resumed.status_code == 200, resumed.get_json()
    assert resumed.get_json()["data"]["session_id"] == session_id
    assert "90,000" in resumed.get_json()["data"]["answer"]

    renamed = client.patch(f"/api/chat/sessions/{session_id}", json={"title": "Ananya fee questions"}, headers=p1)
    assert renamed.status_code == 200
    assert renamed.get_json()["data"]["session"]["title"] == "Ananya fee questions"
    deleted = client.delete(f"/api/chat/sessions/{session_id}", headers=p1)
    assert deleted.status_code == 200
    assert client.get(f"/api/parent/chat/sessions/{session_id}?student_id={ananya_id}", headers=p1).status_code == 404

    # Suggestions are child-scoped and localized.
    sug = client.get(f"/api/parent/chat/suggestions?student_id={ananya_id}&language=te", headers=p1)
    assert sug.status_code == 200
    body = sug.get_json()["data"]
    assert body["language"] == "te" and len(body["suggested_questions"]) >= 3
    assert any("\u0c00" <= ch <= "\u0c7f" for q in body["suggested_questions"] for ch in q)
    assert client.get(f"/api/parent/chat/suggestions?student_id={priya_id}", headers=p1).status_code == 403


def test_parent_invitation_registration_is_single_use_and_hashed(client, helpers, base):
    admin = helpers.bearer(base["admin_token"])
    kiran = helpers.create_student(client, base["admin_token"], roll_number="2400030004", full_name="Kiran Rao",
                                   email="kiran@test.local", password=STUDENT_PASSWORD)
    assert kiran["roll_number"] == "2400030004"

    email = "kiran.parent@example.com"
    created = client.post("/api/admin/parent-invitations",
                          json={"student_id": kiran["id"], "email": email, "expires_hours": 24}, headers=admin)
    assert created.status_code == 201, created.get_json()
    inv = created.get_json()["data"]
    code = inv["invitation_code"]
    assert inv["login_id"] == "parent@2400030004"
    assert len(code) >= 8

    # Only a hash is stored in PostgreSQL, never the plaintext code.
    with client.application.app_context():
        row = db.session.get(ParentInvitation, inv["id"])
        assert row.code_hash != code and code not in row.code_hash and len(row.code_hash) == 64

    # Invitation info requires the exact code, email and login_id; failures are generic.
    info_ok = client.post("/api/parent/invitation-info", json={"login_id": "parent@2400030004", "email": email,
                                                               "invitation_code": code})
    assert info_ok.status_code == 200
    assert info_ok.get_json()["data"]["valid"] is True
    assert info_ok.get_json()["data"]["roll_number"] == "2400030004"
    for bad in ({"login_id": "parent@2400030004", "email": email, "invitation_code": "WRONG-CODE"},
                {"login_id": "parent@2400030004", "email": "other@example.com", "invitation_code": code},
                {"login_id": "parent@2300030001", "email": email, "invitation_code": code}):
        resp = client.post("/api/parent/invitation-info", json=bad)
        assert resp.status_code == 400
        assert resp.get_json()["error"]["code"] == "INVALID_INVITATION"

    register_payload = {"login_id": "parent@2400030004", "email": email, "password": "KiranParent123!",
                        "invitation_code": code, "full_name": "Kiran's Parent", "phone": "9876500044"}

    # Wrong code from register returns the same generic error.
    wrong = client.post("/api/parent/register", json={**register_payload, "invitation_code": "WRONG-CODE"})
    assert wrong.status_code == 400
    assert wrong.get_json()["error"]["code"] == "INVALID_INVITATION"
    assert wrong.get_json()["error"]["message"] == "Invalid or expired parent invitation. Please ask the administrator for a new invitation."

    # Valid registration creates a parent account linked only to Kiran.
    ok = client.post("/api/parent/register", json=register_payload)
    assert ok.status_code == 201, ok.get_json()
    data = ok.get_json()["data"]
    assert data["user"]["role"] == "parent"
    assert data["user"]["login_id"] == "parent@2400030004"
    assert [s["roll_number"] for s in data["user"]["linked_students"]] == ["2400030004"]

    # Invitation is single-use: reusing the code (even for a different account) fails.
    reused = client.post("/api/parent/register", json={**register_payload, "email": email, "full_name": "Second Try"})
    assert reused.status_code == 400 and reused.get_json()["error"]["code"] == "INVALID_INVITATION"

    # New parent can log in and sees only Kiran.
    login = helpers.login(client, "/api/parent/login", "parent@2400030004", "KiranParent123!")
    token = login["token"]
    students = client.get("/api/parent/students", headers=helpers.bearer(token)).get_json()["data"]["students"]
    assert [s["roll_number"] for s in students] == ["2400030004"]
    assert client.get("/api/parent/dashboard", headers=helpers.bearer(token)).status_code == 200

    # A second invitation for a student whose parent login already exists is rejected.
    dup = client.post("/api/admin/parent-invitations", json={"student_id": kiran["id"], "email": email}, headers=admin)
    assert dup.status_code == 409 and dup.get_json()["error"]["code"] == "PARENT_LOGIN_ID_EXISTS"


def test_expired_parent_invitation_is_rejected(client, helpers, base):
    admin = helpers.bearer(base["admin_token"])
    kiran = helpers.create_student(client, base["admin_token"], roll_number="2400030005", full_name="Neha Gupta",
                                   email="neha@test.local", password=STUDENT_PASSWORD)
    created = client.post("/api/admin/parent-invitations",
                          json={"student_id": kiran["id"], "email": "neha.parent@example.com", "expires_hours": 1},
                          headers=admin)
    assert created.status_code == 201
    inv = created.get_json()["data"]

    # Force expiry in the database (moving time forward for one invitation).
    with client.application.app_context():
        row = db.session.get(ParentInvitation, inv["id"])
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.session.commit()

    info = client.post("/api/parent/invitation-info", json={"login_id": inv["login_id"], "email": inv["email"],
                                                            "invitation_code": inv["invitation_code"]})
    assert info.status_code == 400 and info.get_json()["error"]["code"] == "INVALID_INVITATION"
    reg = client.post("/api/parent/register", json={
        "login_id": inv["login_id"], "email": inv["email"], "password": "NehaParent123!",
        "invitation_code": inv["invitation_code"], "full_name": "Neha's Parent",
    })
    assert reg.status_code == 400 and reg.get_json()["error"]["code"] == "INVALID_INVITATION"
    with client.application.app_context():
        assert db.session.query(User).filter_by(email=inv["login_id"]).first() is None


def test_revoking_parent_student_mapping_immediately_removes_access(client, helpers, base):
    # Expired/invalid mapping ids are managed by the admin only.
    parent_id = base["parents"]["p1"]["parent"]["id"]
    rohan_id = base["students"]["rohan"]["id"]
    listing = client.get(f"/api/admin/parent-student-mapping?parent_id={parent_id}", headers=helpers.bearer(base["admin_token"]))
    assert listing.status_code == 200
    mappings = listing.get_json()["data"]["mappings"]
    target = next(m for m in mappings if m["student_id"] == rohan_id)
    assert target["is_verified"] is True

    # Before revoking: access allowed.
    p1 = helpers.bearer(base["tokens"]["parent1"])
    assert client.get(f"/api/parent/dashboard?student_id={rohan_id}", headers=p1).status_code == 200

    removed = client.delete(f"/api/admin/parent-student-mapping/{target['id']}", headers=helpers.bearer(base["admin_token"]))
    assert removed.status_code == 200

    # After revoking: 403 and the student disappears from linked children.
    denied = client.get(f"/api/parent/dashboard?student_id={rohan_id}", headers=p1)
    assert denied.status_code == 403
    assert denied.get_json()["error"]["code"] == "STUDENT_ACCESS_DENIED"
    linked = client.get("/api/parent/students", headers=p1).get_json()["data"]["students"]
    assert [s["roll_number"] for s in linked] == ["2300030001"]

    # Unverified mapping rows also grant no access when created that way.
    parent2_id = base["parents"]["p2"]["parent"]["id"]
    make_unverified = client.post("/api/admin/parent-student-mapping", json={
        "parent_id": parent2_id, "student_id": base["students"]["ananya"]["id"],
        "relationship": "Guardian", "is_verified": False,
    }, headers=helpers.bearer(base["admin_token"]))
    assert make_unverified.status_code == 201
    p2 = helpers.bearer(base["tokens"]["parent2"])
    denied2 = client.get(f"/api/parent/dashboard?student_id={base['students']['ananya']['id']}", headers=p2)
    assert denied2.status_code == 403
