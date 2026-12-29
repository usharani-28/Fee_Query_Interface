"""PostgreSQL schema: connection, tables, constraints, relationships and CRUD."""
from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.database.db_connection import db
from backend.database.models import FeePayment, ParentStudentMapping, StudentProfile

EXPECTED_TABLES = {
    "roles", "users", "student_roster", "student_profiles", "parents", "admin_profiles",
    "parent_student_mapping", "parent_invitations", "fee_categories", "fee_structures", "fee_details",
    "fee_payments", "fee_receipts", "documents", "document_chunks", "chat_sessions", "chat_messages",
    "notifications", "query_logs",
}


def test_connection_targets_dedicated_test_database(app):
    with app.app_context():
        name = db.session.execute(text("SELECT current_database()")).scalar()
        assert name == "fee_query_assistant_test"
        assert db.session.execute(text("SELECT 1")).scalar() == 1


def test_all_tables_exist(app):
    with app.app_context():
        rows = db.session.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).scalars().all()
        assert EXPECTED_TABLES <= set(rows), EXPECTED_TABLES - set(rows)


def test_money_columns_use_numeric(app):
    with app.app_context():
        types = dict(db.session.execute(text(
            "SELECT table_name || '.' || column_name, data_type FROM information_schema.columns "
            "WHERE column_name IN ('amount', 'total_amount') AND table_schema = 'public'")).all())
        assert types and all(t == "numeric" for t in types.values()), types


def test_unique_roll_number_constraint(app, base):
    with app.app_context():
        ananya = db.session.get(StudentProfile, base["students"]["ananya"]["id"])
        clone = StudentProfile(user_id=base["admin"]["id"], roll_number=ananya.roll_number, department="CSE",
                               academic_year="2026-2027", year_of_study=1, semester=1)
        db.session.add(clone)
        with pytest.raises(IntegrityError):
            db.session.flush()
        db.session.rollback()


def test_check_constraint_blocks_non_positive_payment(app, base):
    with app.app_context():
        bad = FeePayment(student_id=base["students"]["rohan"]["id"], amount=Decimal("-1"),
                         payment_method="cash", reference_number="NEG-1", status="verified")
        db.session.add(bad)
        with pytest.raises(IntegrityError):
            db.session.flush()
        db.session.rollback()


def test_parent_student_mapping_is_many_to_many_and_unique(app, base):
    with app.app_context():
        links = ParentStudentMapping.query.all()
        by_parent: dict[int, set[int]] = {}
        for link in links:
            by_parent.setdefault(link.parent_id, set()).add(link.student_id)
        assert any(len(kids) >= 2 for kids in by_parent.values())  # one parent, several children
        first = links[0]
        db.session.add(ParentStudentMapping(parent_id=first.parent_id, student_id=first.student_id, relationship="Copy"))
        with pytest.raises(IntegrityError):
            db.session.flush()
        db.session.rollback()


def test_student_relationships_payments_and_fee_structures(app, base):
    with app.app_context():
        ananya = db.session.get(StudentProfile, base["students"]["ananya"]["id"])
        assert ananya.user.email == "ananya@test.local"
        assert len(ananya.fee_structures) == 1
        assert len(ananya.payments) == 1
        assert ananya.payments[0].receipt is not None


def test_deleting_user_cascades_to_profile(app, base):
    with app.app_context():
        rohan = db.session.get(StudentProfile, base["students"]["rohan"]["id"])
        user_id = rohan.user_id
        db.session.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
        db.session.commit()
        assert db.session.query(StudentProfile).filter_by(user_id=user_id).first() is None


def test_sql_snapshot_contains_no_password_or_invitation_hashes():
    from pathlib import Path

    snapshot = Path(__file__).resolve().parents[1] / "database" / "seed_data.sql"
    if not snapshot.exists():
        return
    content = snapshot.read_text(encoding="utf-8")
    for marker in ("scrypt:", "pbkdf2:", "$2b$", "argon2"):
        assert marker not in content, marker
