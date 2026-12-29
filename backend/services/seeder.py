"""Fictional demo data seeder (clearly labeled demonstration data only).

Creates:
  * roles and one demo administrator (admin@demo.feeassistant.local)
  * an authorized student roster (3 registered demo students + 1 unregistered
    roster entry reserved for testing registration/invitation flows)
  * student accounts, parent accounts (login ID parent@<STUDENT_ROLL_NUMBER>)
    and verified parent-student mappings (one parent has two linked children)
  * fee categories, per-student fee structures, verified offline fee-office
    payments (no online gateway), receipts and in-app notifications
  * optionally: generated fictional sample PDFs ingested through the real RAG
    pipeline (BAAI/bge-m3 embeddings + FAISS)
  * optionally: DEMO_CREDENTIALS.md (gitignored) and database/seed_data.sql
    (generated snapshot of the seeded rows)

All demo accounts share one freshly generated strong password (unless the
caller supplies one). Nothing is hardcoded; credentials are written only to
gitignored local files.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import text

from backend.config import Config
from backend.database.db_connection import db, init_database_schema, raw_connection, reset_database_schema
from backend.database.models import (
    AdminProfile, FeeCategory, FeeDetail, FeePayment, FeeReceipt, FeeStructure, Notification,
    ParentProfile, ParentStudentMapping, Role, StudentProfile, StudentRoster, User,
)
from backend.services.auth_service import ensure_roles
from backend.services.response_service import format_date, format_inr
from backend.utils.security import generate_password, hash_password
from backend.utils.validators import validate_password

logger = logging.getLogger(__name__)

ACADEMIC_YEAR = "2026-2027"
ADMIN_EMAIL = "admin@demo.feeassistant.local"
DEMO_DOMAIN = "demo.feeassistant.local"

ROSTER_SPECS: list[dict[str, Any]] = [
    {"roll_number": "2300030001", "full_name": "Ananya Sharma", "email": f"ananya.sharma@{DEMO_DOMAIN}",
     "department": "CSE", "year_of_study": 2, "semester": 3, "registered": True},
    {"roll_number": "2300030002", "full_name": "Rohan Verma", "email": f"rohan.verma@{DEMO_DOMAIN}",
     "department": "CSE", "year_of_study": 2, "semester": 3, "registered": True},
    {"roll_number": "2300030003", "full_name": "Priya Nair", "email": f"priya.nair@{DEMO_DOMAIN}",
     "department": "ECE", "year_of_study": 2, "semester": 3, "registered": True},
    # Reserved, unregistered roster entry so the roster-verified registration flow can be tested.
    {"roll_number": "2400030004", "full_name": "Kiran Rao", "email": f"kiran.rao@{DEMO_DOMAIN}",
     "department": "CSE", "year_of_study": 1, "semester": 1, "registered": False},
]

STUDENT_SPECS: list[dict[str, Any]] = [
    {"roll_number": "2300030001", "phone": "+91-9000000001"},
    {"roll_number": "2300030002", "phone": "+91-9000000002"},
    {"roll_number": "2300030003", "phone": "+91-9000000003"},
]

CATEGORY_SPECS: list[tuple[str, str, str]] = [
    ("Tuition Fee", "tuition", "Annual tuition fee for the academic program."),
    ("Examination Fee", "exam", "End-semester examination fee."),
    ("Hostel Fee", "hostel", "Optional hostel accommodation and mess fee."),
    ("Transport Fee", "transport", "Optional college bus transport fee."),
    ("Library Fee", "library", "Annual library and digital resources fee."),
    ("Laboratory Fee", "lab", "Annual laboratory usage fee."),
    ("Admission Fee", "admission", "One-time admission fee."),
    ("Other Academic Charges", "other", "Other academic charges such as development and insurance fees."),
]

# category code -> (amount, due date offset in days from seeding date)
STRUCTURE_SPECS: dict[str, dict[str, Any]] = {
    "2300030001": {
        "title": "Fee Structure - B.Tech CSE - 2026-2027 (Year 2, Semester 3)",
        "details": {"tuition": (90000, -60), "exam": (3000, -45), "hostel": (30000, 20),
                    "transport": (12000, 25), "library": (2000, 30), "lab": (8000, 35), "other": (3000, 40)},
    },
    "2300030002": {
        "title": "Fee Structure - B.Tech CSE - 2026-2027 (Year 2, Semester 3)",
        "details": {"tuition": (90000, -60), "exam": (3000, -45), "hostel": (30000, 20),
                    "transport": (12000, 25), "library": (2000, 30), "lab": (8000, 35), "other": (3000, 40)},
    },
    "2300030003": {
        "title": "Fee Structure - B.Tech ECE - 2026-2027 (Year 2, Semester 3)",
        "details": {"tuition": (85000, -60), "exam": (3000, -45), "library": (2000, -45),
                    "lab": (8000, -40), "hostel": (30000, 20), "other": (3000, 40)},
    },
}

# category code, amount, payment date offset (days ago), method, remarks
PAYMENT_SPECS: dict[str, list[tuple[str, int, int, str, str]]] = {
    "2300030001": [
        ("tuition", 60000, 120, "net_banking", "First tuition instalment (demo data)"),
        ("tuition", 30000, 70, "upi", "Second tuition instalment (demo data)"),
        ("exam", 3000, 50, "offline_record", "Examination fee (demo data)"),
        ("hostel", 15000, 12, "upi", "Hostel fee part payment (demo data)"),
    ],
    "2300030002": [
        ("tuition", 45000, 55, "offline_record", "First tuition instalment (demo data)"),
        ("exam", 3000, 40, "cash", "Examination fee (demo data)"),
        ("library", 2000, 38, "upi", "Library fee (demo data)"),
    ],
    "2300030003": [
        ("tuition", 85000, 65, "net_banking", "Tuition fee paid in full (demo data)"),
        ("exam", 3000, 42, "card", "Examination fee (demo data)"),
        ("library", 2000, 42, "upi", "Library fee (demo data)"),
        ("lab", 8000, 38, "offline_record", "Laboratory fee (demo data)"),
    ],
}

PARENT_SPECS: list[dict[str, Any]] = [
    {"full_name": "Sunita Sharma", "login_id": "parent@2300030001", "phone": "+91-9000000011",
     "links": [("2300030001", "Mother"), ("2300030002", "Guardian")]},
    {"full_name": "Rakesh Verma", "login_id": "parent@2300030002", "phone": "+91-9000000012",
     "links": [("2300030002", "Father")]},
    {"full_name": "Meera Nair", "login_id": "parent@2300030003", "phone": "+91-9000000013",
     "links": [("2300030003", "Mother")]},
]

SNAPSHOT_TABLES: list[str] = [
    "roles", "users", "student_roster", "student_profiles", "parents", "admin_profiles",
    "parent_student_mapping", "parent_invitations", "fee_categories", "fee_structures", "fee_details",
    "fee_payments", "fee_receipts", "documents", "document_chunks", "chat_sessions", "chat_messages",
    "notifications", "query_logs",
]


class SeederError(RuntimeError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _rows_exist() -> bool:
    try:
        return db.session.query(User.id).first() is not None
    except Exception:  # noqa: BLE001
        db.session.rollback()
        return False


def seed_demo(*, password: str | None = None, reset: bool = False, ingest_documents: bool = False,
              process_documents: bool = True, dump_sql: bool = False,
              credentials_path: str | Path | None = None,
              sql_output_path: str | Path | None = None) -> dict[str, Any]:
    """Seed fictional demo data. Must be called inside a Flask application context."""
    if not Config.ALLOW_DEMO_SEED:
        raise SeederError("Demo seeding is disabled. Set ALLOW_DEMO_SEED=true in backend/.env to enable fictional demo data.")

    from flask import current_app

    app = current_app._get_current_object()

    if reset:
        db.session.remove()
        reset_database_schema(app)
        init_database_schema(app)
        db.session.remove()
    elif _rows_exist():
        raise SeederError("The database already contains user accounts. Re-run with reset=True (CLI: --reset) to replace all data.")

    demo_password = password if password else generate_password()
    validate_password(demo_password)
    # hash per account so every row gets its own random salt
    today: date = datetime.now(timezone.utc).date()
    now = _now()

    # --- roles + demo admin ------------------------------------------------
    roles = ensure_roles()
    db.session.flush()
    admin = User(email=ADMIN_EMAIL, password_hash=hash_password(demo_password), role_id=roles["admin"].id,
                 full_name="Demo Fee Administrator", is_active=True)
    db.session.add(admin)
    db.session.flush()
    db.session.add(AdminProfile(user_id=admin.id, designation="Fee Office Administrator (Demo)", phone="+91-9000000000"))
    db.session.commit()
    db.session.refresh(admin)

    # --- roster ------------------------------------------------------------
    rosters: dict[str, StudentRoster] = {}
    for spec in ROSTER_SPECS:
        entry = StudentRoster(
            roll_number=spec["roll_number"], full_name=spec["full_name"], email=spec["email"],
            department=spec["department"], academic_year=ACADEMIC_YEAR, year_of_study=spec["year_of_study"],
            semester=spec["semester"], is_registered=bool(spec["registered"]), created_by=admin.id,
        )
        db.session.add(entry)
        rosters[spec["roll_number"]] = entry
    db.session.commit()

    # --- students ----------------------------------------------------------
    students: dict[str, StudentProfile] = {}
    users_by_roll: dict[str, User] = {}
    for spec in STUDENT_SPECS:
        roster = rosters[spec["roll_number"]]
        user = User(email=roster.email, password_hash=hash_password(demo_password), role_id=roles["student"].id,
                    full_name=roster.full_name, is_active=True)
        db.session.add(user)
        db.session.flush()
        profile = StudentProfile(
            user_id=user.id, roster_id=roster.id, roll_number=roster.roll_number, department=roster.department,
            academic_year=roster.academic_year, year_of_study=roster.year_of_study, semester=roster.semester,
            phone=spec["phone"],
        )
        db.session.add(profile)
        db.session.commit()
        db.session.refresh(profile)
        students[roster.roll_number] = profile
        users_by_roll[roster.roll_number] = user

    # --- fee categories ----------------------------------------------------
    categories: dict[str, FeeCategory] = {}
    for name, code, description in CATEGORY_SPECS:
        category = FeeCategory(name=name, code=code, description=description)
        db.session.add(category)
        categories[code] = category
    db.session.commit()

    # --- fee structures, verified offline payments and receipts ------------
    structures: dict[str, FeeStructure] = {}
    for roll, spec in STRUCTURE_SPECS.items():
        student = students[roll]
        details = spec["details"]
        total = sum(Decimal(str(amount)) for amount, _ in details.values())
        structure = FeeStructure(
            student_id=student.id, academic_year=ACADEMIC_YEAR, year_of_study=student.year_of_study,
            semester=student.semester, title=spec["title"], total_amount=total,
            notes="Fictional demonstration fee structure. Amounts are illustrative demo values, not a real fee schedule.",
            created_by=admin.id,
        )
        db.session.add(structure)
        db.session.flush()
        for code, (amount, offset) in details.items():
            db.session.add(FeeDetail(
                fee_structure_id=structure.id, fee_category_id=categories[code].id,
                amount=Decimal(str(amount)), due_date=today + timedelta(days=int(offset)),
                description=f"Demo {categories[code].name.lower()}",
            ))
        db.session.commit()
        db.session.refresh(structure)
        structures[roll] = structure

    payment_counter = 0
    receipts_created = 0
    for roll, specs in PAYMENT_SPECS.items():
        student = students[roll]
        structure = structures[roll]
        for code, amount, days_ago, method, remarks in specs:
            payment_counter += 1
            payment_date = today - timedelta(days=int(days_ago))
            payment = FeePayment(
                student_id=student.id, fee_structure_id=structure.id, fee_category_id=categories[code].id,
                amount=Decimal(str(amount)), payment_date=payment_date, payment_method=method,
                reference_number=f"DEMO-{ACADEMIC_YEAR[:4]}-{payment_counter:04d}", status="verified",
                remarks=remarks, recorded_by=admin.id,
            )
            db.session.add(payment)
            db.session.flush()
            db.session.add(FeeReceipt(payment_id=payment.id, receipt_number=f"RCPT-{payment_date.year}-{payment.id:06d}"))
            receipts_created += 1
        db.session.commit()

    # --- parents and verified mappings -------------------------------------
    parents_by_login: dict[str, User] = {}
    for spec in PARENT_SPECS:
        user = User(email=spec["login_id"], password_hash=hash_password(demo_password), role_id=roles["parent"].id,
                    full_name=spec["full_name"], is_active=True)
        db.session.add(user)
        db.session.flush()
        parent = ParentProfile(user_id=user.id, phone=spec["phone"])
        db.session.add(parent)
        db.session.flush()
        for roll, relationship in spec["links"]:
            db.session.add(ParentStudentMapping(
                parent_id=parent.id, student_id=students[roll].id, relationship=relationship, is_verified=True,
            ))
        db.session.commit()
        parents_by_login[spec["login_id"]] = user

    # --- in-app notifications ----------------------------------------------
    a = students["2300030001"]
    r = students["2300030002"]
    p = students["2300030003"]
    due_ananya = format_date((today + timedelta(days=20)).isoformat())
    due_priya = format_date((today + timedelta(days=20)).isoformat())
    notifications: list[tuple[int, str, str, str, str, int | None, bool]] = [
        (users_by_roll["2300030001"].id, "Fee payment recorded",
         "Payment of Rs. 30,000.00 towards Tuition Fee has been verified and added to your fee record.",
         "payment", "success", a.id, True),
        (users_by_roll["2300030001"].id, "Upcoming fee deadline",
         f"Rs. 40,000.00 is currently outstanding. The next fee deadline is {due_ananya} for Hostel Fee. "
         "Payments are recorded at the fee office.", "deadline", "warning", a.id, False),
        (users_by_roll["2300030002"].id, "Overdue fee alert",
         "Rs. 98,000.00 is outstanding, including overdue tuition fee. Please clear the dues at the fee office.",
         "deadline", "warning", r.id, False),
        (users_by_roll["2300030002"].id, "Fee payment recorded",
         "Payments towards Examination Fee and Library Fee have been verified and added to your fee record.",
         "payment", "success", r.id, False),
        (users_by_roll["2300030003"].id, "Upcoming fee deadline",
         f"Rs. 33,000.00 is currently outstanding. The next fee deadline is {due_priya} for Hostel Fee.",
         "deadline", "warning", p.id, False),
        (parents_by_login["parent@2300030001"].id, "Linked student fee summary",
         "You can now view the verified fee summaries, payment history and receipts of Ananya Sharma and Rohan Verma from your parent dashboard.",
         "general", "info", a.id, False),
        (parents_by_login["parent@2300030001"].id, "Fee reminder for linked student",
         "Ananya Sharma has Rs. 40,000.00 outstanding. The next fee deadline is 20 days from today for Hostel Fee.",
         "deadline", "warning", a.id, False),
        (parents_by_login["parent@2300030002"].id, "Overdue fee alert for Rohan Verma",
         "Rohan Verma has Rs. 98,000.00 outstanding, including overdue tuition fee. Please contact the fee office.",
         "deadline", "warning", r.id, False),
        (parents_by_login["parent@2300030003"].id, "Fee reminder for Priya Nair",
         "Priya Nair has Rs. 33,000.00 outstanding. The next fee deadline is 20 days from today for Hostel Fee.",
         "deadline", "warning", p.id, False),
        (admin.id, "Demo data loaded",
         "Fictional demonstration data (demo accounts, fee structures, verified payments and receipts) has been seeded. This data is not real.",
         "general", "info", None, False),
    ]
    for user_id, title, message, category, severity, related_student_id, is_read in notifications:
        db.session.add(Notification(
            user_id=user_id, title=title, message=message, category=category, severity=severity,
            related_student_id=related_student_id, is_read=is_read,
        ))
    db.session.commit()

    # --- optional document ingestion (real embedding + FAISS pipeline) ------
    ingest_results: list[dict[str, Any]] = []
    if ingest_documents:
        from backend.scripts.generate_sample_data import generate_sample_documents
        from backend.services.document_service import ingest_sample_documents

        generate_sample_documents()
        ingest_results = ingest_sample_documents(admin_user=admin, process=process_documents)

    # --- optional SQL snapshot ---------------------------------------------
    snapshot_path: str | None = None
    if dump_sql:
        target = Path(sql_output_path) if sql_output_path else Config.DATABASE_DIR / "seed_data.sql"
        _write_sql_snapshot(app, target)
        snapshot_path = str(target)

    credentials: dict[str, Any] = {
        "generated_at": now.isoformat(),
        "demo_note": "Fictional demonstration data for the Education Fee Query Assistant academic project. Not real people or fee records.",
        "password": demo_password,
        "shared_password_for_all_demo_accounts": True,
        "admin": {"email": ADMIN_EMAIL, "full_name": "Demo Fee Administrator", "password": demo_password},
        "students": [
            {
                "roll_number": spec["roll_number"], "full_name": rosters[spec["roll_number"]].full_name,
                "email": rosters[spec["roll_number"]].email, "department": rosters[spec["roll_number"]].department,
                "password": demo_password,
            }
            for spec in STUDENT_SPECS
        ],
        "parents": [
            {
                "login_id": spec["login_id"], "full_name": spec["full_name"], "password": demo_password,
                "linked_students": [
                    {"roll_number": roll, "full_name": rosters[roll].full_name, "relationship": rel}
                    for roll, rel in spec["links"]
                ],
            }
            for spec in PARENT_SPECS
        ],
        "available_for_registration_demo": {
            "roll_number": "2400030004", "full_name": "Kiran Rao", "email": f"kiran.rao@{DEMO_DOMAIN}",
            "department": "CSE", "academic_year": ACADEMIC_YEAR, "year_of_study": 1, "semester": 1,
            "note": "This roster entry is intentionally unregistered so the student registration flow can be demonstrated. "
                    "After registering the student, an administrator can invite a parent for login ID parent@2400030004.",
        },
        "sample_documents": ingest_results,
        "sql_snapshot": snapshot_path,
        "counts": {
            "students_registered": len(STUDENT_SPECS), "parents": len(PARENT_SPECS),
            "fee_categories": len(CATEGORY_SPECS), "fee_structures": len(STRUCTURE_SPECS),
            "payments": payment_counter, "receipts": receipts_created, "notifications": len(notifications),
        },
    }

    if credentials_path:
        write_credentials_file(credentials, Path(credentials_path))
        credentials["credentials_file"] = str(credentials_path)

    return credentials


def write_credentials_file(credentials: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [
        "# Demo Credentials - LOCAL ONLY (DO NOT COMMIT OR SHARE)",
        "",
        "> Generated by `python run.py seed-demo` from **fictional demonstration data**.",
        "> This file is listed in `.gitignore`. Delete it after testing if you do not need it.",
        "",
        f"Generated at: {credentials['generated_at']}",
        "",
        "## Shared demo password",
        "",
        "All seeded demo accounts use this freshly generated password:",
        "",
        "```",
        credentials["password"],
        "```",
        "",
        "## Administrator",
        "",
        "| Role | Email | Password |",
        "|------|-------|----------|",
        f"| Admin | `{credentials['admin']['email']}` | `{credentials['admin']['password']}` |",
        "",
        "## Students",
        "",
        "| Roll number | Name | Department | Email | Password |",
        "|-------------|------|------------|-------|----------|",
    ]
    for s in credentials["students"]:
        lines.append(f"| `{s['roll_number']}` | {s['full_name']} | {s['department']} | `{s['email']}` | `{s['password']}` |")
    lines += [
        "",
        "## Parents",
        "",
        "| Login ID | Name | Linked students | Password |",
        "|----------|------|-----------------|----------|",
    ]
    for p in credentials["parents"]:
        linked = ", ".join(f"{x['full_name']} ({x['roll_number']}, {x['relationship']})" for x in p["linked_students"])
        lines.append(f"| `{p['login_id']}` | {p['full_name']} | {linked} | `{p['password']}` |")
    roster = credentials["available_for_registration_demo"]
    lines += [
        "",
        "## Student registration / parent invitation demo",
        "",
        f"The roster entry `{roster['roll_number']}` ({roster['full_name']}) is intentionally unregistered.",
        f"Register it at the Student Register page with department `{roster['department']}`, "
        f"academic year `{roster['academic_year']}`, year of study `{roster['year_of_study']}`, semester `{roster['semester']}` "
        f"and any valid email/password. Then log in as admin, create a parent invitation for this student using an email of your choice, "
        f"and complete parent registration with login ID `parent@{roster['roll_number']}` and the one-time invitation code.",
        "",
        "Student registration requires a matching roster entry, so arbitrary roll numbers will be rejected with HTTP 403.",
        "",
        "## Notes",
        "",
        "- No real personal data is used. Names, emails, phone numbers and amounts are fictional demonstration data.",
        "- Payments are **admin-verified offline fee-office records**; no live payment gateway exists.",
        "- `admin@demo.feeassistant.local` was created by the seeder for demonstration. For a real deployment use `python run.py create-admin`.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# SQL snapshot export (generated from the live seeded database)
# ---------------------------------------------------------------------------
# Secrets never written to database/seed_data.sql. Accounts restored from the snapshot
# are locked (the placeholder is not a valid hash) until an admin resets the password
# or `python run.py seed-demo --reset` is used instead.
SNAPSHOT_REDACTED_COLUMNS = {("users", "password_hash"), ("parent_invitations", "code_hash")}


def _sql_literal(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    if isinstance(value, datetime):
        text_value = value.isoformat()
    elif isinstance(value, date):
        text_value = value.isoformat()
    elif isinstance(value, (dict, list)):
        return "'" + json.dumps(value, ensure_ascii=False).replace("'", "''") + "'::jsonb"
    else:
        text_value = str(value)
    return "'" + text_value.replace("'", "''") + "'"


def _write_sql_snapshot(app, path: Path) -> None:
    """Write an INSERT snapshot of the seeded demo tables (real rows from PostgreSQL)."""
    lines: list[str] = [
        "-- ============================================================================",
        "-- Education Fee Query Assistant - generated demo data snapshot",
        "-- ============================================================================",
        "-- This file is GENERATED by `python run.py seed-demo` from the real seeded",
        "-- PostgreSQL rows. It contains FICTIONAL demonstration data only.",
        "--",
        "-- WARNING: running this file replaces all rows in the tables below",
        "-- (TRUNCATE ... RESTART IDENTITY CASCADE). Do not run it on a database that",
        "-- contains real data. The canonical schema is database/schema.sql.",
        "--",
        "-- Password hashes and invitation-code hashes are REDACTED: accounts loaded",
        "-- from this file cannot log in until an administrator resets their password.",
        "-- For a working demo use `python run.py seed-demo --reset` instead.",
        "-- ============================================================================",
        "",
        "BEGIN;",
        "",
        "TRUNCATE TABLE " + ", ".join(SNAPSHOT_TABLES) + " RESTART IDENTITY CASCADE;",
        "",
    ]
    with raw_connection(app) as conn:
        for table in SNAPSHOT_TABLES:
            columns = [r[0] for r in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = %s ORDER BY ordinal_position",
                (table,),
            ).fetchall()]
            rows = conn.execute(f'SELECT * FROM "{table}" ORDER BY id').fetchall() if columns else []
            lines.append(f"-- {table}: {len(rows)} row(s)")
            redact = {i for i, c in enumerate(columns) if (table, c) in SNAPSHOT_REDACTED_COLUMNS}
            for row in rows:
                values = ", ".join(
                    _sql_literal(f"!redacted-{c}-{row[columns.index('id')]}" if i in redact else value)
                    for i, (c, value) in enumerate(zip(columns, row))
                )
                cols_sql = ", ".join(f'"{c}"' for c in columns)
                lines.append(f'INSERT INTO "{table}" ({cols_sql}) VALUES ({values});')
            if columns and "id" in columns:
                lines.append(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                    f"COALESCE((SELECT MAX(id) FROM \"{table}\"), 0) + 1, false);"
                )
            lines.append("")
    lines += ["COMMIT;", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


__all__ = ["seed_demo", "write_credentials_file", "SeederError", "ADMIN_EMAIL", "ACADEMIC_YEAR"]
