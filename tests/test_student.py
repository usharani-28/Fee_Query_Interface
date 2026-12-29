"""Student-facing feature tests: own fees, payments, receipts, profile, notifications, chat."""
from __future__ import annotations

from backend.services.response_service import format_date


def test_student_dashboard_fees_and_payments_use_own_records(client, helpers, base):
    token = base["tokens"]["ananya"]
    headers = helpers.bearer(token)
    student_id = base["students"]["ananya"]["id"]

    dash = client.get("/api/student/dashboard", headers=headers)
    assert dash.status_code == 200
    data = dash.get_json()["data"]
    assert data["student"]["roll_number"] == "2300030001"
    assert data["student"]["full_name"] == "Ananya Sharma"
    assert data["student"]["id"] == student_id
    summary = data["summary"]
    assert summary["total_fee"] == 90000
    assert summary["total_paid"] == 20000
    assert summary["outstanding"] == 70000
    assert summary["status"] == "partial"
    assert summary["has_fee_structure"] is True
    assert summary["payments_count"] == 1
    assert [c["category_code"] for c in summary["categories"]] == ["tuition", "hostel"]
    tuition = next(c for c in summary["categories"] if c["category_code"] == "tuition")
    hostel = next(c for c in summary["categories"] if c["category_code"] == "hostel")
    assert tuition["paid"] == 20000 and tuition["outstanding"] == 40000 and tuition["status"] == "partial"
    assert hostel["paid"] == 0 and hostel["outstanding"] == 30000 and hostel["status"] == "unpaid"
    assert len(data["recent_payments"]) == 1
    assert "no online payment gateway" in summary["note"].lower()

    fees = client.get("/api/student/fees", headers=headers)
    assert fees.status_code == 200
    fdata = fees.get_json()["data"]
    assert fdata["student"]["id"] == student_id
    assert len(fdata["fee_structures"]) == 1
    structure = fdata["fee_structures"][0]
    assert structure["title"] == "Fee Structure 2026-2027"
    assert structure["total_amount"] == 90000
    assert {d["category_code"] for d in structure["details"]} == {"tuition", "hostel"}
    # Categories endpoint is readable by any authenticated role.
    codes = [c["code"] for c in fdata["categories"]]
    assert {"tuition", "hostel", "exam", "library", "transport"} <= set(codes)

    payments = client.get("/api/student/payments", headers=headers)
    assert payments.status_code == 200
    pdata = payments.get_json()["data"]
    assert pdata["payments_count"] == 1
    assert pdata["total_paid"] == 20000 and pdata["outstanding"] == 70000
    assert pdata["online_gateway_enabled"] is False
    row = pdata["payments"][0]
    assert row["amount"] == 20000
    assert row["payment_method"] == "upi"
    assert row["status"] == "verified"
    assert row["reference_number"] == "TEST-REF-0001"
    assert row["category_name"] == "Tuition Fee"
    assert row["receipt"]["receipt_number"].startswith("RCPT-")


def test_student_without_fee_structure_gets_clean_empty_state(client, helpers, base):
    token = helpers.bearer(base["tokens"]["priya"])
    # Remove Priya's only structure (no payments reference it).
    structure_id = base["structures"]["priya"]["id"]
    deleted = client.delete(f"/api/admin/fees/structures/{structure_id}", headers=helpers.bearer(base["admin_token"]))
    assert deleted.status_code == 200

    dash = client.get("/api/student/dashboard", headers=token)
    assert dash.status_code == 200
    summary = dash.get_json()["data"]["summary"]
    assert summary["has_fee_structure"] is False
    assert summary["status"] == "no_fee_structure"
    assert summary["total_fee"] == 0 and summary["outstanding"] == 0
    fees = client.get("/api/student/fees", headers=token).get_json()["data"]
    assert fees["fee_structures"] == []
    payments = client.get("/api/student/payments", headers=token).get_json()["data"]
    assert payments["payments"] == []
    # Chat still answers cleanly without inventing amounts.
    chat = client.post("/api/student/chat", json={"message": "How much fee is pending?"}, headers=token)
    assert chat.status_code == 200
    answer = chat.get_json()["data"]["answer"]
    assert "do not have a fee structure" in answer.lower() or "no fee structure" in answer.lower()


def test_student_profile_update_and_validation(client, helpers, base):
    headers = helpers.bearer(base["tokens"]["ananya"])
    profile = client.get("/api/student/profile", headers=headers)
    assert profile.status_code == 200
    pdata = profile.get_json()["data"]
    assert pdata["profile"]["roll_number"] == "2300030001"
    assert pdata["login_id"] == "ananya@test.local"
    assert pdata["profile"]["phone"] == "9876500001"

    # Student-editable fields: full name and phone. Academic fields stay admin-managed.
    updated = client.put("/api/student/profile", json={
        "full_name": "Ananya S. Sharma", "phone": "+91 98765 00099",
        "roll_number": "9999999999", "department": "ECE", "academic_year": "2030-2031",
    }, headers=headers)
    assert updated.status_code == 200, updated.get_json()
    user = updated.get_json()["data"]["user"]
    assert user["full_name"] == "Ananya S. Sharma"
    assert user["phone"] == "+91-9876500099" or "9876500099" in str(user["phone"]).replace(" ", "")
    assert user["student_profile"]["roll_number"] == "2300030001"
    assert user["student_profile"]["department"] == "CSE"
    assert user["student_profile"]["academic_year"] == "2026-2027"

    me = client.get("/api/auth/me", headers=headers).get_json()["data"]["user"]
    assert me["full_name"] == "Ananya S. Sharma"

    # Invalid phone fails validation and leaves data unchanged.
    bad = client.put("/api/student/profile", json={"phone": "not-a-phone"}, headers=headers)
    assert bad.status_code == 422
    bad_name = client.put("/api/student/profile", json={"full_name": "A"}, headers=headers)
    assert bad_name.status_code == 422

    # Generic /api/auth/me profile update also works for parent accounts.
    parent_headers = helpers.bearer(base["tokens"]["parent1"])
    p_update = client.put("/api/auth/me", json={"full_name": "Suresh K. Sharma", "phone": "9876500021"}, headers=parent_headers)
    assert p_update.status_code == 200
    parent_profile = client.get("/api/parent/profile", headers=parent_headers).get_json()["data"]
    assert parent_profile["account"]["full_name"] == "Suresh K. Sharma"
    assert parent_profile["parent_profile"]["login_id"] == "parent@2300030001"
    assert [s["roll_number"] for s in parent_profile["students"]] == ["2300030001", "2300030002"]


def test_student_chat_personal_questions_grounded_in_records(client, helpers, base):
    headers = helpers.bearer(base["tokens"]["ananya"])
    ananya_id = base["students"]["ananya"]["id"]

    questions = [
        ("How much fee is pending?", ["70,000"]),
        ("What is my total fee and how much has been paid?", ["90,000", "20,000"]),
        ("Show my payment history.", ["20,000", "TEST-REF-0001"]),
    ]
    session_id = None
    for question, expected_tokens in questions:
        payload = {"message": question}
        if session_id:
            payload["session_id"] = session_id
        resp = client.post("/api/student/chat", json=payload, headers=headers)
        assert resp.status_code == 200, resp.get_json()
        data = resp.get_json()["data"]
        session_id = data["session_id"]
        assert data["grounded"] is True
        assert data["records_used"] is True
        assert data["documents_used"] is False
        assert data["provider"] == "extractive_fallback"  # no GEMINI_API_KEY in tests
        assert data["sources"] and all(s["type"] == "records" for s in data["sources"])
        assert data["sources"][0]["detail"] == "Ananya Sharma (2300030001)"
        for token in expected_tokens:
            assert token in data["answer"], (question, data["answer"])
        assert "Ananya" in data["answer"] or "2300030001" in data["answer"]
        # Sources at the message level match top-level sources.
        assistant_message = data["assistant_message"]
        assert assistant_message["role"] == "assistant"
        assert assistant_message["sources"] == data["sources"]

    # Last date question uses the real earliest outstanding due date from own records.
    dash = client.get("/api/student/dashboard", headers=headers).get_json()["data"]["summary"]
    due_date_display = format_date(dash["next_due_date"]["due_date"])
    due = client.post("/api/student/chat", json={"message": "What is the last date for fee payment?"}, headers=headers)
    assert due.status_code == 200
    ddata = due.get_json()["data"]
    assert ddata["records_used"] is True
    assert due_date_display in ddata["answer"], (due_date_display, ddata["answer"])
    assert "40,000" in ddata["answer"] or "30,000" in ddata["answer"]

    # Session history contains the stored turns.
    history = client.get("/api/student/chat/history", headers=headers)
    assert history.status_code == 200
    hdata = history.get_json()["data"]
    assert hdata["total_sessions"] == 2  # first three messages share one session, last date created another
    assert sum(s["message_count"] for s in hdata["sessions"]) == 8
    assert hdata["total_messages"] == 8

    # Sessions list and suggestions work; empty message is rejected.
    assert client.get("/api/student/chat/sessions", headers=headers).status_code == 200
    assert client.post("/api/student/chat", json={"message": "   "}, headers=headers).status_code == 422
    sug = client.get("/api/student/chat/suggestions?language=hi", headers=headers)
    assert sug.status_code == 200
    assert sug.get_json()["data"]["language"] == "hi"
    assert any("\u0900" <= ch <= "\u097f" for q in sug.get_json()["data"]["suggested_questions"] for ch in q)


def test_student_chat_cannot_target_another_student_or_admin(client, helpers, base):
    headers = helpers.bearer(base["tokens"]["ananya"])
    other_id = base["students"]["rohan"]["id"]

    # student_id is always forced to the logged-in student's own profile.
    denied = client.post("/api/student/chat", json={"message": "How much fee is pending?", "student_id": other_id},
                         headers=headers)
    assert denied.status_code == 403
    assert denied.get_json()["error"]["code"] == "STUDENT_ACCESS_DENIED"

    own = client.post("/api/student/chat", json={"message": "How much fee is pending?", "student_id": base["students"]["ananya"]["id"]},
                      headers=headers)
    assert own.status_code == 200
    session_id = own.get_json()["data"]["session_id"]

    # Another student cannot read or delete the session.
    rohan_headers = helpers.bearer(base["tokens"]["rohan"])
    assert client.get(f"/api/chat/sessions/{session_id}", headers=rohan_headers).status_code == 404
    assert client.delete(f"/api/chat/sessions/{session_id}", headers=rohan_headers).status_code == 404
    assert client.get(f"/api/student/chat/sessions/{session_id}", headers=rohan_headers).status_code == 404
    assert client.post("/api/chat/message", json={"message": "Hi", "session_id": session_id},
                       headers=rohan_headers).status_code == 404

    # Students cannot use admin endpoints or the admin login to escalate.
    assert client.get("/api/admin/users", headers=headers).status_code == 403
    assert client.post("/api/admin/notifications", json={"title": "x", "message": "y"}, headers=headers).status_code == 403
    assert client.post("/api/documents/upload", headers=headers).status_code == 403
    assert client.post("/api/admin/login", json={"email": "ananya@test.local",
                                                 "password": base["passwords"]["student"]}).status_code == 401


def test_student_notifications_broadcast_read_and_ownership(client, helpers, base):
    admin = helpers.bearer(base["admin_token"])
    ananya = helpers.bearer(base["tokens"]["ananya"])
    rohan = helpers.bearer(base["tokens"]["rohan"])

    sent = client.post("/api/admin/notifications", json={
        "title": "Fee office notice", "message": "Please clear pending dues at the fee office.",
        "category": "deadline", "severity": "warning", "target_role": "student",
    }, headers=admin)
    assert sent.status_code == 201, sent.get_json()
    assert sent.get_json()["data"]["notified_count"] == 3  # three active students

    inbox = client.get("/api/student/notifications", headers=ananya).get_json()["data"]
    assert inbox["unread_count"] == 1
    assert inbox["notifications"][0]["title"] == "Fee office notice"
    note_id = inbox["notifications"][0]["id"]

    # Another student cannot mark Ananya's notification as read.
    assert client.post(f"/api/student/notifications/{note_id}/read", headers=rohan).status_code == 404
    assert client.post(f"/api/chat/notifications/{note_id}/read", headers=rohan).status_code in (404, 405)

    read = client.post(f"/api/student/notifications/{note_id}/read", headers=ananya)
    assert read.status_code == 200
    assert read.get_json()["data"]["unread_count"] == 0
    assert read.get_json()["data"]["notification"]["is_read"] is True

    # Second broadcast then read-all.
    client.post("/api/admin/notifications", json={"title": "Second notice", "message": "Library fee deadline updated.",
                                                  "target_role": "student"}, headers=admin)
    assert client.get("/api/student/notifications", headers=ananya).get_json()["data"]["unread_count"] == 1
    all_read = client.post("/api/student/notifications/read-all", headers=ananya)
    assert all_read.status_code == 200
    assert all_read.get_json()["data"]["updated"] == 1
    assert client.get("/api/student/notifications", headers=ananya).get_json()["data"]["unread_count"] == 0

    # Parent notifications work through the parent endpoint.
    parent = helpers.bearer(base["tokens"]["parent1"])
    assert client.post("/api/admin/notifications", json={"title": "Parent notice", "message": "Parent-teacher meeting on Friday.",
                                                         "target_role": "parent"}, headers=admin).status_code == 201
    pinbox = client.get("/api/parent/notifications", headers=parent).get_json()["data"]
    assert pinbox["unread_count"] == 1
    pnote = pinbox["notifications"][0]["id"]
    assert client.post(f"/api/parent/notifications/{pnote}/read", headers=parent).status_code == 200
    assert client.get("/api/parent/notifications", headers=parent).get_json()["data"]["unread_count"] == 0
