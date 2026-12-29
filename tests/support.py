"""Shared deterministic test doubles and helpers for the pytest suite."""
from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta
from typing import Any

import fitz
import numpy as np

FAKE_MODEL_NAME = "fake-hash-embedder-v1"
FAKE_DIM = 128

ADMIN_EMAIL = "admin@test.local"
ADMIN_PASSWORD = "AdminPass123!"
STUDENT_PASSWORD = "StudentPass123!"
PARENT_PASSWORD = "ParentPass123!"


class FakeEmbeddingGenerator:
    """Deterministic lexical hash embedder used only in tests.

    It behaves like the real EmbeddingGenerator interface (``encode``, ``load``,
    ``dim``, ``model_name``, ``model_info``) so the complete RAG pipeline can be
    exercised quickly on CPU without loading BAAI/bge-m3.
    """

    def __init__(self) -> None:
        self._loaded = False
        self.encode_calls = 0

    # -- interface expected by document_service / retriever / pipeline_status
    @property
    def model_name(self) -> str:
        return FAKE_MODEL_NAME

    @property
    def dim(self) -> int:
        return FAKE_DIM

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def load(self) -> None:
        self._loaded = True

    def model_info(self) -> dict[str, Any]:
        return {
            "model_name": FAKE_MODEL_NAME,
            "dimension": FAKE_DIM,
            "loaded": self._loaded,
            "device": "cpu",
            "using_fallback": False,
            "is_test_double": True,
        }

    def encode(self, texts: Any) -> np.ndarray:
        self.encode_calls += 1
        single = isinstance(texts, str)
        items = [texts] if single else list(texts)
        rows: list[np.ndarray] = []
        for text in items:
            vec = np.zeros(FAKE_DIM, dtype=np.float32)
            for token in re.findall(r"[a-z0-9]+", str(text or "").lower()):
                if len(token) < 2:
                    continue
                bucket = int.from_bytes(hashlib.md5(token.encode("utf-8")).digest()[:4], "big") % FAKE_DIM
                vec[bucket] += 1.0
            norm = float(np.linalg.norm(vec))
            if norm > 0:
                vec /= norm
            rows.append(vec)
        return np.vstack(rows).astype(np.float32)


def make_pdf_bytes(pages: list[str] | str, *, title: str | None = None) -> bytes:
    """Create a small, real (fictional) text PDF using PyMuPDF."""
    if isinstance(pages, str):
        pages = [pages]
    doc = fitz.open()
    for text in pages:
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 60), text, fontsize=10)
    if title:
        doc.set_metadata({"title": title})
    data = doc.tobytes()
    doc.close()
    return data


def future(days: int = 30) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def past(days: int = 1) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


class ApiHelper:
    """Small wrapper around Flask's test client for readable API tests."""

    def __init__(self, app) -> None:
        self.app = app

    # -- generic helpers
    @staticmethod
    def bearer(token: str | None) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"} if token else {}

    @staticmethod
    def json_body(resp) -> dict[str, Any]:
        data = resp.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    def login(self, client, path: str, identifier: str, password: str) -> dict[str, Any]:
        resp = client.post(path, json={"email": identifier, "password": password})
        body = self.json_body(resp)
        assert resp.status_code == 200, (path, resp.status_code, body)
        return body["data"]

    def login_token(self, client, path: str, identifier: str, password: str) -> str:
        return self.login(client, path, identifier, password)["token"]

    # -- direct setup of accounts (auth API itself is tested separately)
    def create_admin(self, email: str = ADMIN_EMAIL, password: str = ADMIN_PASSWORD) -> dict[str, Any]:
        from backend.database.db_connection import db
        from backend.database.models import AdminProfile
        from backend.services.auth_service import create_user_directly

        with self.app.app_context():
            user, _ = create_user_directly(role_name="admin", email=email, full_name="Test Fee Administrator",
                                           password=password)
            db.session.add(AdminProfile(user_id=user.id, designation="Fee Administrator"))
            db.session.commit()
            admin_id = user.id
        return {"id": admin_id, "email": email, "password": password}

    def create_student(self, client, admin_token: str, *, roll_number: str, full_name: str, email: str,
                       department: str = "CSE", academic_year: str = "2026-2027", year_of_study: int = 1,
                       semester: int = 1, password: str = STUDENT_PASSWORD, phone: str | None = None) -> dict[str, Any]:
        payload = {
            "full_name": full_name, "email": email, "roll_number": roll_number, "department": department,
            "academic_year": academic_year, "year_of_study": year_of_study, "semester": semester,
            "password": password,
        }
        if phone:
            payload["phone"] = phone
        resp = client.post("/api/admin/students", json=payload, headers=self.bearer(admin_token))
        body = self.json_body(resp)
        assert resp.status_code == 201, (resp.status_code, body)
        student = body["data"]["student"]
        student["password"] = password
        return student

    def create_parent(self, client, admin_token: str, *, login_id: str, full_name: str,
                      student_ids: list[int], password: str = PARENT_PASSWORD) -> dict[str, Any]:
        payload = {"full_name": full_name, "login_id": login_id, "student_ids": student_ids,
                   "password": password, "relationship": "Parent"}
        resp = client.post("/api/admin/parents", json=payload, headers=self.bearer(admin_token))
        body = self.json_body(resp)
        assert resp.status_code == 201, (resp.status_code, body)
        data = body["data"]
        data["password"] = password
        return data

    def add_roster(self, client, admin_token: str, *, roll_number: str, full_name: str, email: str,
                   department: str = "CSE", academic_year: str = "2026-2027", year_of_study: int = 1,
                   semester: int = 1) -> dict[str, Any]:
        payload = {
            "roll_number": roll_number, "full_name": full_name, "email": email, "department": department,
            "academic_year": academic_year, "year_of_study": year_of_study, "semester": semester,
        }
        resp = client.post("/api/admin/roster", json=payload, headers=self.bearer(admin_token))
        body = self.json_body(resp)
        assert resp.status_code == 201, (resp.status_code, body)
        return body["data"]["roster_entry"]

    def add_category(self, client, admin_token: str, name: str, code: str, description: str | None = None) -> dict[str, Any]:
        payload = {"name": name, "code": code}
        if description:
            payload["description"] = description
        resp = client.post("/api/admin/fees/categories", json=payload, headers=self.bearer(admin_token))
        body = self.json_body(resp)
        assert resp.status_code == 201, (resp.status_code, body)
        return body["data"]["category"]

    def create_structure(self, client, admin_token: str, *, student_id: int, details: list[dict[str, Any]],
                         academic_year: str | None = None, year_of_study: int | None = None,
                         semester: int | None = None, title: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"student_id": student_id, "details": details}
        if academic_year:
            payload["academic_year"] = academic_year
        if year_of_study is not None:
            payload["year_of_study"] = year_of_study
        if semester is not None:
            payload["semester"] = semester
        if title:
            payload["title"] = title
        resp = client.post("/api/admin/fees/structures", json=payload, headers=self.bearer(admin_token))
        body = self.json_body(resp)
        assert resp.status_code == 201, (resp.status_code, body)
        return body["data"]["structure"]

    def record_payment(self, client, admin_token: str, *, student_id: int, amount: float,
                       category_id: int | None = None, structure_id: int | None = None,
                       payment_date: str | None = None, reference_number: str | None = None,
                       payment_method: str = "offline_record") -> dict[str, Any]:
        payload: dict[str, Any] = {"student_id": student_id, "amount": amount,
                                    "payment_method": payment_method}
        if category_id is not None:
            payload["fee_category_id"] = category_id
        if structure_id is not None:
            payload["fee_structure_id"] = structure_id
        if payment_date:
            payload["payment_date"] = payment_date
        if reference_number:
            payload["reference_number"] = reference_number
        resp = client.post("/api/admin/fees/payments", json=payload, headers=self.bearer(admin_token))
        body = self.json_body(resp)
        assert resp.status_code == 201, (resp.status_code, body)
        return body["data"]

    def create_roster_entry_only(self, client, admin_token: str, **kwargs) -> dict[str, Any]:
        return self.add_roster(client, admin_token, **kwargs)
