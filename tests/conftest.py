"""Pytest fixtures: temporary test database, temporary file dirs, fake embedder and base data."""
from __future__ import annotations

import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import Config  # noqa: E402
from backend.database import db_connection  # noqa: E402
from backend.database.db_connection import db  # noqa: E402
from dataclasses import dataclass  # noqa: E402

from tests.support import (  # noqa: E402
    ADMIN_EMAIL, ADMIN_PASSWORD, FAKE_DIM, FAKE_MODEL_NAME, PARENT_PASSWORD, STUDENT_PASSWORD,
    ApiHelper, FakeEmbeddingGenerator, future, past,
)


@pytest.fixture(scope="session")
def embedding_generator() -> FakeEmbeddingGenerator:
    return FakeEmbeddingGenerator()


@pytest.fixture(scope="session")
def app(tmp_path_factory, embedding_generator):
    """Create the Flask app once against the dedicated PostgreSQL test database."""
    from backend.app import create_app
    from backend.config import TestingConfig
    from backend.services import receipt_service
    from rag_pipeline.embedding_generator import set_embedding_generator
    from rag_pipeline.vector_store import set_vector_store, VectorStore

    url = TestingConfig.SQLALCHEMY_DATABASE_URI or ""
    if "fee_query_assistant_test" not in url:
        pytest.exit(
            "Refusing to run tests: TEST_DATABASE_URL must point to the dedicated "
            "'fee_query_assistant_test' database (got a different database name).",
            returncode=2,
        )

    tmp = tmp_path_factory.mktemp("fqa-tests")
    upload_dir = tmp / "uploads"
    processed_dir = tmp / "processed"
    vector_dir = tmp / "vector_index"
    vector_meta_dir = tmp / "vector_meta"
    evaluation_dir = tmp / "evaluation"
    for folder in (upload_dir, processed_dir, vector_dir, vector_meta_dir, evaluation_dir):
        folder.mkdir(parents=True, exist_ok=True)

    # Point all file-writing services at temporary directories (never the project data).
    Config.UPLOAD_DIR = upload_dir
    Config.PROCESSED_DIR = processed_dir
    Config.VECTOR_DIR = vector_dir
    Config.VECTOR_META_DIR = vector_meta_dir
    Config.EVALUATION_DIR = evaluation_dir
    Config.MAX_UPLOAD_MB = 25
    # Lexical fake embeddings need a low floor; the lexical relevance guard still checks topical overlap.
    Config.RAG_MIN_SCORE = 0.05
    Config.RAG_STRONG_SCORE = 0.96
    receipt_service.RECEIPTS_DIR = processed_dir / "receipts"

    app = create_app(TestingConfig)
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    app.config["_TEST_TMP"] = str(tmp)

    # Session-wide test doubles for embedding generation and vector storage.
    set_embedding_generator(embedding_generator)
    set_vector_store(VectorStore(index_dir=vector_dir, meta_dir=vector_meta_dir,
                                 embedding_model=FAKE_MODEL_NAME))
    yield app
    set_embedding_generator(None)
    set_vector_store(None)


@pytest.fixture(autouse=True)
def fresh_database_and_index(app, embedding_generator, request):
    """Reset schema, FAISS index and rate-limit state before every test."""
    from backend.services import receipt_service
    from backend.services.query_service import set_rag_chain
    from backend.utils import rate_limit
    from rag_pipeline.embedding_generator import set_embedding_generator
    from rag_pipeline.llm_generator import set_llm_generator
    from rag_pipeline.vector_store import VectorStore, set_vector_store

    tmp = Path(app.config["_TEST_TMP"])
    # Keep test files isolated per test.
    for folder in (Config.UPLOAD_DIR, Config.PROCESSED_DIR, tmp / "vector_index", tmp / "vector_meta"):
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True, exist_ok=True)
    receipt_service.RECEIPTS_DIR = Config.PROCESSED_DIR / "receipts"
    receipt_service.RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)

    with app.app_context():
        db.session.remove()
        db_connection.reset_database_schema(app)
        db_connection.init_database_schema(app, ROOT / "database" / "schema.sql")
        db.session.remove()

        store = VectorStore(index_dir=Config.VECTOR_DIR, meta_dir=Config.VECTOR_META_DIR,
                            embedding_model=FAKE_MODEL_NAME)
        store.reset(FAKE_DIM, FAKE_MODEL_NAME)
        set_vector_store(store)
        set_embedding_generator(embedding_generator)
        set_llm_generator(None)
        set_rag_chain(None)
        embedding_generator.encode_calls = 0

        rate_limit._BUCKETS.clear()
        previous_rate = Config.RATE_LIMIT_ENABLED
        previous_upload_mb = Config.MAX_UPLOAD_MB
        Config.RATE_LIMIT_ENABLED = False
        Config.MAX_UPLOAD_MB = 25
        try:
            yield
        finally:
            db.session.remove()
            Config.RATE_LIMIT_ENABLED = previous_rate
            Config.MAX_UPLOAD_MB = previous_upload_mb
            set_rag_chain(None)


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def helpers(app) -> ApiHelper:
    return ApiHelper(app)


@pytest.fixture
def base(client, helpers) -> dict:
    """Seed a small fictional college dataset through the real admin/API flows.

    - Admin account.
    - Students: Ananya (CSE, 2300030001), Rohan (CSE, 2300030002), Priya (ECE, 2300030003).
    - Categories: Tuition (tuition), Hostel (hostel), Exam (exam), Library (library), Transport (transport).
    - Fee structures: Ananya 60,000 tuition + 30,000 hostel = 90,000;
      Rohan 60,000 tuition; Priya 55,000 tuition.
    - One verified payment for Ananya: 20,000 tuition -> outstanding 70,000.
    - Parent 1 (parent@2300030001) linked to Ananya + Rohan (multi-child).
    - Parent 2 (parent@2300030003) linked to Priya only.
    """
    admin = helpers.create_admin()
    admin_token = helpers.login_token(client, "/api/admin/login", admin["email"], ADMIN_PASSWORD)

    students = {
        "ananya": helpers.create_student(
            client, admin_token, roll_number="2300030001", full_name="Ananya Sharma",
            email="ananya@test.local", department="CSE", password=STUDENT_PASSWORD, phone="9876500001",
        ),
        "rohan": helpers.create_student(
            client, admin_token, roll_number="2300030002", full_name="Rohan Verma",
            email="rohan@test.local", department="CSE", password=STUDENT_PASSWORD,
        ),
        "priya": helpers.create_student(
            client, admin_token, roll_number="2300030003", full_name="Priya Nair",
            email="priya@test.local", department="ECE", password=STUDENT_PASSWORD,
        ),
    }

    categories = {
        "tuition": helpers.add_category(client, admin_token, "Tuition Fee", "tuition"),
        "hostel": helpers.add_category(client, admin_token, "Hostel Fee", "hostel"),
        "exam": helpers.add_category(client, admin_token, "Examination Fee", "exam"),
        "library": helpers.add_category(client, admin_token, "Library Fee", "library"),
        "transport": helpers.add_category(client, admin_token, "Transport Fee", "transport"),
    }

    ananya_structure = helpers.create_structure(
        client, admin_token, student_id=students["ananya"]["id"], title="Fee Structure 2026-2027",
        details=[
            {"fee_category_id": categories["tuition"]["id"], "amount": 60000, "due_date": future(30)},
            {"fee_category_id": categories["hostel"]["id"], "amount": 30000, "due_date": future(45)},
        ],
    )
    rohan_structure = helpers.create_structure(
        client, admin_token, student_id=students["rohan"]["id"], title="Fee Structure 2026-2027",
        details=[{"fee_category_id": categories["tuition"]["id"], "amount": 60000, "due_date": future(30)}],
    )
    priya_structure = helpers.create_structure(
        client, admin_token, student_id=students["priya"]["id"], title="Fee Structure 2026-2027",
        details=[{"fee_category_id": categories["tuition"]["id"], "amount": 55000, "due_date": future(30)}],
    )

    ananya_payment = helpers.record_payment(
        client, admin_token, student_id=students["ananya"]["id"], category_id=categories["tuition"]["id"],
        structure_id=ananya_structure["id"], amount=20000, payment_date=past(1),
        reference_number="TEST-REF-0001", payment_method="gpay",  # alias -> upi
    )
    ananya_receipt = ananya_payment["receipt"]

    parent1 = helpers.create_parent(
        client, admin_token, login_id="parent@2300030001", full_name="Suresh Sharma",
        student_ids=[students["ananya"]["id"], students["rohan"]["id"]], password=PARENT_PASSWORD,
    )
    parent2 = helpers.create_parent(
        client, admin_token, login_id="parent@2300030003", full_name="Lakshmi Nair",
        student_ids=[students["priya"]["id"]], password=PARENT_PASSWORD,
    )

    tokens = {
        "admin": admin_token,
        "ananya": helpers.login_token(client, "/api/auth/login", students["ananya"]["email"], STUDENT_PASSWORD),
        "rohan": helpers.login_token(client, "/api/auth/login", students["rohan"]["email"], STUDENT_PASSWORD),
        "priya": helpers.login_token(client, "/api/auth/login", students["priya"]["email"], STUDENT_PASSWORD),
        "parent1": helpers.login_token(client, "/api/parent/login", "parent@2300030001", PARENT_PASSWORD),
        "parent2": helpers.login_token(client, "/api/parent/login", "parent@2300030003", PARENT_PASSWORD),
    }

    return {
        "admin": admin,
        "admin_token": admin_token,
        "students": students,
        "categories": categories,
        "structures": {"ananya": ananya_structure, "rohan": rohan_structure, "priya": priya_structure},
        "ananya_payment": ananya_payment,
        "ananya_receipt": ananya_receipt,
        "parents": {"p1": parent1, "p2": parent2},
        "tokens": tokens,
        "passwords": {"student": STUDENT_PASSWORD, "parent": PARENT_PASSWORD},
    }
