"""Cross-cutting REST API behaviour: health, JSON error format, status codes, language
endpoints, chat session ownership and secret hygiene."""
from __future__ import annotations


def test_health_reports_database(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert data["status"] == "ok" and data["database"] == "connected"


def test_unknown_route_returns_json_404(client):
    resp = client.get("/api/does-not-exist")
    assert resp.status_code == 404
    body = resp.get_json()
    assert body["success"] is False and "code" in body["error"]


def test_wrong_method_returns_405(client):
    assert client.delete("/api/health").status_code == 405


def test_validation_errors_use_consistent_shape(client):
    resp = client.post("/api/auth/login", json={})
    assert resp.status_code in (400, 422)
    body = resp.get_json()
    assert body["success"] is False and body["error"]["message"]


def test_malformed_json_body_is_rejected(client):
    resp = client.post("/api/auth/login", data="{not json", content_type="application/json")
    assert resp.status_code in (400, 422)


def test_language_detect_and_normalize_endpoints(client):
    resp = client.post("/api/language/detect", json={"text": "హాస్టల్ ఫీజు ఎంత?"})
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert data["language"] == "te" and data["tokens"]
    resp = client.post("/api/language/normalize", json={"text": "Fee ₹ ३०,००० kitna hai?"})
    data = resp.get_json()["data"]
    assert "30,000" in data["normalized"] and data["language"] == "mixed"
    assert client.post("/api/language/detect", json={"text": ""}).status_code == 422


def test_chat_sessions_are_private_to_their_owner(client, helpers, base):
    ananya = helpers.bearer(base["tokens"]["ananya"])
    rohan = helpers.bearer(base["tokens"]["rohan"])
    first = client.post("/api/student/chat", json={"message": "How much fee is pending?"}, headers=ananya)
    session_id = first.get_json()["data"]["session_id"]

    sessions = client.get("/api/chat/sessions", headers=ananya).get_json()["data"]
    assert session_id in [s["id"] for s in sessions["sessions"]]
    history = client.get(f"/api/chat/history?session_id={session_id}", headers=ananya)
    assert history.status_code == 200 and "pending" in str(history.get_json()).lower()

    # another student can neither read nor delete it
    assert client.get(f"/api/chat/sessions/{session_id}", headers=rohan).status_code in (403, 404)
    assert client.delete(f"/api/chat/sessions/{session_id}", headers=rohan).status_code in (403, 404)
    # /api/chat/history always returns the caller's own sessions only
    rohan_history = client.get(f"/api/chat/history?session_id={session_id}", headers=rohan).get_json()["data"]
    assert session_id not in [s["id"] for s in rohan_history["sessions"]]
    assert "2300030001" not in str(rohan_history)

    assert client.delete(f"/api/chat/sessions/{session_id}", headers=ananya).status_code == 200
    assert client.get(f"/api/chat/sessions/{session_id}", headers=ananya).status_code == 404


def test_responses_never_expose_password_hashes_or_secrets(client, helpers, base):
    h = helpers.bearer(base["tokens"]["admin"])
    for url in ("/api/admin/students", "/api/admin/parents", "/api/admin/users", "/api/auth/me"):
        text = client.get(url, headers=h).get_data(as_text=True)
        assert "password_hash" not in text and "$2b$" not in text and "pbkdf2" not in text and "scrypt" not in text
    me = client.get("/api/auth/me", headers=helpers.bearer(base["tokens"]["ananya"])).get_data(as_text=True)
    assert "JWT_SECRET" not in me and "GEMINI_API_KEY" not in me


def test_cors_allows_only_configured_origin(client):
    ok = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert ok.headers.get("Access-Control-Allow-Origin") == "http://localhost:5173"
    evil = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert evil.headers.get("Access-Control-Allow-Origin") is None
