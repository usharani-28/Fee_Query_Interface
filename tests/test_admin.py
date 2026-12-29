"""Admin portal: dashboard/analytics, student & parent management, parent-student mapping,
fee management (including the /api/fees aliases) and role restrictions."""
from __future__ import annotations

from tests.support import PARENT_PASSWORD, future


def _data(helpers, resp):
    return helpers.json_body(resp)["data"]


def _find_password(payload):
    if isinstance(payload, dict):
        for key in ("password", "new_password", "temporary_password", "generated_password"):
            if isinstance(payload.get(key), str):
                return payload[key]
        for value in payload.values():
            found = _find_password(value)
            if found:
                return found
    return None


def test_dashboard_and_analytics_reflect_database(client, helpers, base):
    h = helpers.bearer(base["tokens"]["admin"])
    dash = client.get("/api/admin/dashboard", headers=h)
    assert dash.status_code == 200
    text = str(_data(helpers, dash))
    assert "3" in text  # three students seeded through the API
    analytics = client.get("/api/admin/analytics", headers=h)
    assert analytics.status_code == 200
    assert isinstance(_data(helpers, analytics), dict)


def test_admin_endpoints_reject_students_and_parents(client, helpers, base):
    for who in ("ananya", "parent1"):
        h = helpers.bearer(base["tokens"][who])
        for method, url in (("GET", "/api/admin/dashboard"), ("GET", "/api/admin/students"),
                            ("POST", "/api/admin/parents"), ("GET", "/api/admin/analytics"),
                            ("GET", "/api/fees"), ("POST", "/api/fees")):
            resp = client.open(url, method=method, headers=h, json={})
            assert resp.status_code == 403, (who, url, resp.status_code)


def test_student_search_update_and_delete(client, helpers, base):
    h = helpers.bearer(base["tokens"]["admin"])
    found = _data(helpers, client.get("/api/admin/students?search=2300030003", headers=h))["students"]
    assert [s["roll_number"] for s in found] == ["2300030003"]

    sid = base["students"]["priya"]["id"]
    upd = client.put(f"/api/admin/students/{sid}", json={"semester": 4, "phone": "9876500099"}, headers=h)
    assert upd.status_code == 200, helpers.json_body(upd)
    detail = str(_data(helpers, client.get(f"/api/admin/students/{sid}", headers=h)))
    assert "9876500099" in detail

    bad = client.put(f"/api/admin/students/{sid}", json={"semester": 42}, headers=h)
    assert bad.status_code in (400, 422)

    assert client.delete(f"/api/admin/students/{sid}", headers=h).status_code == 200
    login = client.post("/api/auth/login", json={"identifier": "priya@test.local", "password": base["passwords"]["student"]})
    assert login.status_code in (401, 403)
    assert client.get("/api/student/fees", headers=helpers.bearer(base["tokens"]["priya"])).status_code in (401, 403)


def test_duplicate_roll_number_is_rejected(client, helpers, base):
    h = helpers.bearer(base["tokens"]["admin"])
    resp = client.post("/api/admin/students", headers=h, json={
        "full_name": "Copy Cat", "roll_number": "2300030001", "email": "copy@test.local",
        "department": "CSE", "academic_year": "2026-2027", "year_of_study": 1, "semester": 1,
        "password": "StudentPass123!",
    })
    assert resp.status_code == 409, helpers.json_body(resp)


def test_parent_login_id_format_is_enforced(client, helpers, base):
    h = helpers.bearer(base["tokens"]["admin"])
    sid = base["students"]["rohan"]["id"]
    for login_id in ("dad@example.com", "parent@", "parent@abc", "parent@9999999999"):
        resp = client.post("/api/admin/parents", headers=h, json={
            "full_name": "Bad Format", "login_id": login_id, "student_ids": [sid], "password": PARENT_PASSWORD})
        assert resp.status_code in (400, 404, 409, 422), (login_id, resp.status_code)
    # the roll number in the login ID must belong to one of the linked students
    mismatch = client.post("/api/admin/parents", headers=h, json={
        "full_name": "Wrong Child", "login_id": "parent@2300030001", "student_ids": [sid], "password": PARENT_PASSWORD})
    assert mismatch.status_code == 422
    # duplicate parent login ID
    dup = client.post("/api/admin/parents", headers=h, json={
        "full_name": "Second", "login_id": "parent@2300030001",
        "student_ids": [base["students"]["ananya"]["id"]], "password": PARENT_PASSWORD})
    assert dup.status_code == 409
    # correct format for an existing student works and can log in
    ok = client.post("/api/admin/parents", headers=h, json={
        "full_name": "Rakesh Verma", "login_id": "parent@2300030002", "student_ids": [sid], "password": PARENT_PASSWORD})
    assert ok.status_code == 201, helpers.json_body(ok)
    login = client.post("/api/parent/login", json={"login_id": "parent@2300030002", "password": PARENT_PASSWORD})
    assert login.status_code == 200


def test_roll_number_is_never_accepted_as_parent_password(client, helpers, base):
    resp = client.post("/api/parent/login", json={"login_id": "parent@2300030001", "password": "2300030001"})
    assert resp.status_code == 401


def test_parent_password_reset_invalidates_old_password(client, helpers, base):
    h = helpers.bearer(base["tokens"]["admin"])
    parents = _data(helpers, client.get("/api/admin/parents?search=2300030003", headers=h))["parents"]
    pid = parents[0]["id"]
    reset = client.post(f"/api/admin/parents/{pid}/reset-password", headers=h)
    assert reset.status_code == 200
    new_password = _find_password(_data(helpers, reset))
    assert new_password and new_password != PARENT_PASSWORD
    old = client.post("/api/parent/login", json={"login_id": "parent@2300030003", "password": PARENT_PASSWORD})
    assert old.status_code == 401
    new = client.post("/api/parent/login", json={"login_id": "parent@2300030003", "password": new_password})
    assert new.status_code == 200
    assert "password_hash" not in str(helpers.json_body(reset))


def test_link_and_unlink_parent_student_mapping(client, helpers, base):
    h = helpers.bearer(base["tokens"]["admin"])
    parents = _data(helpers, client.get("/api/admin/parents?search=2300030003", headers=h))["parents"]
    pid = parents[0]["id"]
    rohan = base["students"]["rohan"]["id"]
    link = client.post("/api/admin/parent-student-mapping", headers=h,
                       json={"parent_id": pid, "student_id": rohan, "relationship": "Guardian"})
    assert link.status_code == 201, helpers.json_body(link)
    mapping_id = _data(helpers, link)["mapping"]["id"]
    again = client.post("/api/admin/parent-student-mapping", headers=h,
                        json={"parent_id": pid, "student_id": rohan, "relationship": "Guardian"})
    assert again.status_code == 409

    p2 = helpers.bearer(base["tokens"]["parent2"])
    kids = _data(helpers, client.get("/api/parent/students", headers=p2))
    assert "2300030002" in str(kids)
    assert client.get(f"/api/parent/fees?student_id={rohan}", headers=p2).status_code == 200

    assert client.delete(f"/api/admin/parent-student-mapping/{mapping_id}", headers=h).status_code == 200
    assert client.get(f"/api/parent/fees?student_id={rohan}", headers=p2).status_code in (403, 404)


def test_fee_crud_through_api_fees_aliases(client, helpers, base):
    h = helpers.bearer(base["tokens"]["admin"])
    listed = _data(helpers, client.get("/api/fees", headers=h))
    assert listed["count"] == 3

    rohan = base["students"]["rohan"]["id"]
    create = client.post("/api/fees", headers=h, json={
        "student_id": rohan, "title": "Fee Structure 2027-2028", "academic_year": "2027-2028",
        "year_of_study": 2, "semester": 3,
        "details": [{"fee_category_id": base["categories"]["tuition"]["id"], "amount": 61000, "due_date": future(60)},
                    {"fee_category_id": base["categories"]["transport"]["id"], "amount": 12000, "due_date": future(60)}],
    })
    assert create.status_code == 201, helpers.json_body(create)
    structure = _data(helpers, create)["structure"]
    assert structure["total_amount"] == 73000

    sid = structure["id"]
    upd = client.put(f"/api/fees/{sid}", headers=h, json={
        "details": [{"fee_category_id": base["categories"]["tuition"]["id"], "amount": 65000, "due_date": future(60)}]})
    assert upd.status_code == 200, helpers.json_body(upd)
    assert _data(helpers, upd)["structure"]["total_amount"] == 65000

    neg = client.post("/api/fees", headers=h, json={
        "student_id": rohan, "title": "Bad", "academic_year": "2028-2029", "year_of_study": 3, "semester": 5,
        "details": [{"fee_category_id": base["categories"]["tuition"]["id"], "amount": -5, "due_date": future(60)}]})
    assert neg.status_code in (400, 422)

    assert client.delete(f"/api/fees/{sid}", headers=h).status_code == 200
    assert _data(helpers, client.get("/api/fees", headers=h))["count"] == 3


def test_record_payment_updates_balances_and_issues_receipt(client, helpers, base):
    h = helpers.bearer(base["tokens"]["admin"])
    rohan = base["students"]["rohan"]["id"]
    pay = client.post("/api/admin/fees/payments", headers=h, json={
        "student_id": rohan, "fee_category_id": base["categories"]["tuition"]["id"],
        "fee_structure_id": base["structures"]["rohan"]["id"], "amount": 25000, "payment_date": future(0),
        "payment_method": "cash", "reference_number": "ADM-TEST-0001"})
    assert pay.status_code == 201, helpers.json_body(pay)
    data = _data(helpers, client.get("/api/student/payments", headers=helpers.bearer(base["tokens"]["rohan"])))
    assert data["total_paid"] == 25000 and data["outstanding"] == 35000
    dup = client.post("/api/admin/fees/payments", headers=h, json={
        "student_id": rohan, "fee_category_id": base["categories"]["tuition"]["id"], "amount": 100,
        "payment_date": future(0), "payment_method": "cash", "reference_number": "ADM-TEST-0001"})
    assert dup.status_code == 409


def test_category_management(client, helpers, base):
    h = helpers.bearer(base["tokens"]["admin"])
    created = client.post("/api/admin/fees/categories", headers=h, json={"name": "Sports Fee", "code": "sports"})
    assert created.status_code == 201
    cid = _data(helpers, created)["category"]["id"]
    dup = client.post("/api/admin/fees/categories", headers=h, json={"name": "Sports Fee", "code": "sports"})
    assert dup.status_code == 409
    codes = [c["code"] for c in _data(helpers, client.get("/api/fees/categories", headers=helpers.bearer(base["tokens"]["ananya"])))["categories"]]
    assert "sports" in codes
    assert client.delete(f"/api/admin/fees/categories/{cid}", headers=h).status_code == 200
