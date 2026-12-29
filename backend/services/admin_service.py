"""Administrator management services: students, roster, parents, mappings, invitations, users."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from backend.database.db_connection import db
from backend.database.models import (
    FeePayment, ParentInvitation, ParentProfile, ParentStudentMapping, Role, StudentProfile,
    StudentRoster, User,
)
from backend.services.auth_service import PARENT_LOGIN_RE, create_user_directly, ensure_roles
from backend.services.serializers import (
    serialize_invitation, serialize_mapping, serialize_parent, serialize_roster, serialize_student,
    serialize_user,
)
from backend.services import analytics_service
from backend.utils.errors import ApiError
from backend.utils.security import generate_invitation_code, hash_invitation_code, hash_password
from backend.utils.validators import (
    clean_string, parse_bool, validate_academic_year, validate_email, validate_int, validate_password,
    validate_phone, validate_roll_number, validate_semester, validate_year_of_study,
)

ROSTER_FIELDS = ("department", "academic_year", "year_of_study", "semester")


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Users & dashboard
# ---------------------------------------------------------------------------
def list_users(role: str | None = None, search: str | None = None) -> list[dict[str, Any]]:
    query = db.session.query(User).join(Role, User.role_id == Role.id)
    if role:
        query = query.filter(Role.name == role)
    if search:
        like = f"%{search.strip()}%"
        query = query.filter(db.or_(User.full_name.ilike(like), User.email.ilike(like)))
    users = query.order_by(User.created_at.desc(), User.id.desc()).all()
    return [serialize_user(u) for u in users]


def get_admin_dashboard() -> dict[str, Any]:
    overview = analytics_service.get_overview()
    fee_analytics = analytics_service.get_fee_analytics()
    query_analytics = analytics_service.get_query_analytics()
    recent_payments = (
        db.session.query(FeePayment)
        .order_by(FeePayment.payment_date.desc(), FeePayment.id.desc())
        .limit(6)
        .all()
    )
    from backend.services.fee_service import list_pending_dues, payment_to_dict

    pending_students = [
        {
            "student_id": s["student_id"], "full_name": s["full_name"],
            "roll_number": s["roll_number"], "department": s["department"],
            "outstanding": s["outstanding"], "status": s["status"],
            "next_due_date": s.get("next_due_date"),
        }
        for s in list_pending_dues()[:8]
    ]
    return {
        "overview": overview,
        "fee_analytics": fee_analytics,
        "query_analytics": {
            "queries_total": query_analytics["queries_total"],
            "grounded_rate_percent": query_analytics["grounded_rate_percent"],
            "avg_response_time_ms": query_analytics["avg_response_time_ms"],
            "languages": query_analytics["languages"],
            "top_questions": query_analytics["top_questions"],
            "queries_per_day": query_analytics["queries_per_day"],
            "recent_queries": query_analytics["recent_queries"],
        },
        "recent_payments": [payment_to_dict(p, include_student=True) for p in recent_payments],
        "pending_students": pending_students,
    }


def get_admin_profile(user: User) -> dict[str, Any]:
    profile = user.admin_profile
    return {
        "user": serialize_user(user),
        "profile": {
            "id": profile.id if profile else None,
            "designation": profile.designation if profile else None,
            "phone": profile.phone if profile else None,
        },
        "account_note": "Administrator accounts are provisioned only through the secure local CLI or demo seeding. Public admin registration is disabled.",
    }


# ---------------------------------------------------------------------------
# Roster (pre-authorized student academic details)
# ---------------------------------------------------------------------------
def _roster_payload_from(data: dict[str, Any], *, partial: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if not partial or "roll_number" in data:
        out["roll_number"] = validate_roll_number(data.get("roll_number"))
    if not partial or "full_name" in data:
        out["full_name"] = clean_string(data.get("full_name"), "full_name", min_len=2, max_len=150)
    if not partial or "email" in data:
        out["email"] = validate_email(data.get("email"))
    if not partial or "department" in data:
        out["department"] = clean_string(data.get("department"), "department", min_len=2, max_len=100)
    if not partial or "academic_year" in data:
        out["academic_year"] = validate_academic_year(data.get("academic_year"))
    if not partial or "year_of_study" in data:
        out["year_of_study"] = validate_year_of_study(data.get("year_of_study"))
    if not partial or "semester" in data:
        out["semester"] = validate_semester(data.get("semester"))
    return out


def list_roster(search: str | None = None) -> list[dict[str, Any]]:
    query = db.session.query(StudentRoster)
    if search:
        like = f"%{search.strip()}%"
        query = query.filter(db.or_(
            StudentRoster.roll_number.ilike(like), StudentRoster.full_name.ilike(like),
            StudentRoster.email.ilike(like), StudentRoster.department.ilike(like),
        ))
    rows = query.order_by(StudentRoster.roll_number).all()
    return [serialize_roster(r) for r in rows]


def create_roster(admin_user: User, data: dict[str, Any]) -> dict[str, Any]:
    fields = _roster_payload_from(data)
    if db.session.query(StudentRoster.id).filter(StudentRoster.roll_number == fields["roll_number"]).first():
        raise ApiError(409, "A roster entry already exists for this roll number.", "ROSTER_EXISTS")
    entry = StudentRoster(**fields, is_registered=False, created_by=admin_user.id)
    db.session.add(entry)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "A roster entry already exists for this roll number.", "ROSTER_EXISTS")
    db.session.refresh(entry)
    return serialize_roster(entry)


def update_roster(entry_id: int, data: dict[str, Any]) -> dict[str, Any]:
    entry = db.session.get(StudentRoster, entry_id)
    if entry is None:
        raise ApiError(404, "Roster entry not found.", "ROSTER_NOT_FOUND")
    if entry.is_registered:
        raise ApiError(
            409, "This roster entry is linked to a registered student. Update the student profile instead.",
            "ROSTER_LOCKED",
        )
    fields = _roster_payload_from(data, partial=True)
    if "roll_number" in fields and fields["roll_number"] != entry.roll_number:
        if db.session.query(StudentRoster.id).filter(
            StudentRoster.roll_number == fields["roll_number"], StudentRoster.id != entry.id
        ).first():
            raise ApiError(409, "Another roster entry already uses this roll number.", "ROSTER_EXISTS")
    for key, value in fields.items():
        setattr(entry, key, value)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "Roster update conflicts with existing data.", "ROSTER_CONFLICT")
    db.session.refresh(entry)
    return serialize_roster(entry)


def delete_roster(entry_id: int) -> None:
    entry = db.session.get(StudentRoster, entry_id)
    if entry is None:
        raise ApiError(404, "Roster entry not found.", "ROSTER_NOT_FOUND")
    if entry.is_registered:
        raise ApiError(409, "A registered student is linked to this roster entry and cannot be removed.", "ROSTER_LOCKED")
    db.session.delete(entry)
    db.session.commit()


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------
def _get_student(student_id: int) -> StudentProfile:
    student = db.session.get(StudentProfile, student_id)
    if student is None:
        raise ApiError(404, "Student not found.", "STUDENT_NOT_FOUND")
    return student


def list_students(search: str | None = None) -> list[dict[str, Any]]:
    query = db.session.query(StudentProfile).join(User, StudentProfile.user_id == User.id)
    if search:
        like = f"%{search.strip()}%"
        query = query.filter(db.or_(
            StudentProfile.roll_number.ilike(like), User.full_name.ilike(like), User.email.ilike(like),
            StudentProfile.department.ilike(like),
        ))
    students = query.order_by(StudentProfile.roll_number).all()
    return [serialize_student(s, include_fee=True) for s in students]


def get_student_detail(student_id: int) -> dict[str, Any]:
    student = _get_student(student_id)
    parents = []
    for link in student.parent_links:
        parent = link.parent
        if parent and parent.user:
            parents.append({
                "mapping_id": link.id, "parent_id": parent.id, "full_name": parent.user.full_name,
                "login_id": parent.user.email, "relationship": link.relationship, "is_verified": link.is_verified,
            })
    return {
        "student": serialize_student(student, include_fee=True),
        "account": serialize_user(student.user),
        "linked_parents": parents,
        "note": "Payments are admin-verified fee-office records; no live payment gateway exists.",
    }


def create_student(admin_user: User, data: dict[str, Any]) -> dict[str, Any]:
    full_name = clean_string(data.get("full_name"), "full_name", min_len=2, max_len=150)
    email = validate_email(data.get("email"))
    roll = validate_roll_number(data.get("roll_number"))
    department = clean_string(data.get("department"), "department", min_len=2, max_len=100)
    academic_year = validate_academic_year(data.get("academic_year"))
    year_of_study = validate_year_of_study(data.get("year_of_study"))
    semester = validate_semester(data.get("semester"))
    phone = validate_phone(data.get("phone"), required=False)
    password_raw = data.get("password")
    if password_raw not in (None, ""):
        validate_password(password_raw)

    if db.session.query(StudentProfile.id).filter(StudentProfile.roll_number == roll).first():
        raise ApiError(409, "A student account already exists for this roll number.", "STUDENT_EXISTS")
    roster = db.session.query(StudentRoster).filter(StudentRoster.roll_number == roll).first()
    if roster is not None and roster.is_registered:
        raise ApiError(409, "This roll number is already registered to a student account.", "STUDENT_EXISTS")

    user, generated = create_user_directly(
        role_name="student", email=email, full_name=full_name, password=password_raw or None,
    )
    if roster is None:
        roster = StudentRoster(
            roll_number=roll, full_name=full_name, email=email, department=department,
            academic_year=academic_year, year_of_study=year_of_study, semester=semester,
            is_registered=True, created_by=admin_user.id,
        )
        db.session.add(roster)
        db.session.flush()
    else:
        roster.is_registered = True
    student = StudentProfile(
        user_id=user.id, roster_id=roster.id, roll_number=roll, department=department,
        academic_year=academic_year, year_of_study=year_of_study, semester=semester, phone=phone,
    )
    db.session.add(student)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "Student creation conflicts with existing data.", "STUDENT_CONFLICT")
    db.session.refresh(student)
    return {
        "student": serialize_student(student, include_fee=True),
        "generated_password": generated,
        "credentials_note": "The password is shown only once. Share it securely with the student." if generated else None,
    }


def update_student(student_id: int, data: dict[str, Any]) -> dict[str, Any]:
    student = _get_student(student_id)
    user = student.user
    if "full_name" in data and data.get("full_name") not in (None, ""):
        user.full_name = clean_string(data.get("full_name"), "full_name", min_len=2, max_len=150)
    if "email" in data and data.get("email") not in (None, ""):
        email = validate_email(data.get("email"))
        clash = db.session.query(User.id).filter(func.lower(User.email) == email, User.id != user.id).first()
        if clash:
            raise ApiError(409, "Another account already uses this email.", "EMAIL_EXISTS")
        user.email = email
    if "department" in data and data.get("department") not in (None, ""):
        student.department = clean_string(data.get("department"), "department", min_len=2, max_len=100)
    if "academic_year" in data and data.get("academic_year") not in (None, ""):
        student.academic_year = validate_academic_year(data.get("academic_year"))
    if "year_of_study" in data and data.get("year_of_study") not in (None, ""):
        student.year_of_study = validate_year_of_study(data.get("year_of_study"))
    if "semester" in data and data.get("semester") not in (None, ""):
        student.semester = validate_semester(data.get("semester"))
    if "phone" in data:
        student.phone = validate_phone(data.get("phone"), required=False)
    if "is_active" in data:
        active = parse_bool(data.get("is_active"), True)
        user.is_active = active
        if not active:
            user.token_version = int(user.token_version or 0) + 1  # force logout
    if "password" in data and data.get("password") not in (None, ""):
        user.password_hash = hash_password(validate_password(data.get("password")))
        user.token_version = int(user.token_version or 0) + 1
    roster = db.session.get(StudentRoster, student.roster_id) if student.roster_id else None
    if roster is not None:
        roster.full_name = user.full_name
        roster.email = user.email
        roster.department = student.department
        roster.academic_year = student.academic_year
        roster.year_of_study = student.year_of_study
        roster.semester = student.semester
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "Student update conflicts with existing data.", "STUDENT_CONFLICT")
    db.session.refresh(student)
    return {"student": serialize_student(student, include_fee=True)}


def delete_student(student_id: int) -> None:
    student = _get_student(student_id)
    from backend.database.models import FeePayment

    if db.session.query(FeePayment.id).filter(FeePayment.student_id == student.id).first():
        raise ApiError(
            409,
            "This student has verified payment records and cannot be deleted. Deactivate the account instead.",
            "STUDENT_HAS_PAYMENTS",
        )
    user = student.user
    roster = db.session.get(StudentRoster, student.roster_id) if student.roster_id else None
    try:
        if user is not None:
            db.session.delete(user)  # cascades profile, fee structures/details, parent mappings
        else:
            db.session.delete(student)
        db.session.flush()
        if roster is not None:
            roster.is_registered = False
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "Student could not be deleted because related records depend on it. Deactivate instead.", "STUDENT_DELETE_CONFLICT")


def reset_student_password(student_id: int) -> dict[str, Any]:
    from backend.utils.security import generate_password

    student = _get_student(student_id)
    new_password = generate_password()
    student.user.password_hash = hash_password(new_password)
    student.user.token_version = int(student.user.token_version or 0) + 1
    db.session.commit()
    return {
        "student_id": student.id, "roll_number": student.roll_number, "email": student.user.email,
        "generated_password": new_password,
        "credentials_note": "The new password is shown only once. Share it securely with the student.",
    }


# ---------------------------------------------------------------------------
# Parents
# ---------------------------------------------------------------------------
def _get_parent(parent_id: int) -> ParentProfile:
    parent = db.session.get(ParentProfile, parent_id)
    if parent is None:
        raise ApiError(404, "Parent account not found.", "PARENT_NOT_FOUND")
    return parent


def list_parents(search: str | None = None) -> list[dict[str, Any]]:
    query = db.session.query(ParentProfile).join(User, ParentProfile.user_id == User.id)
    if search:
        like = f"%{search.strip()}%"
        query = query.filter(db.or_(
            User.full_name.ilike(like), User.email.ilike(like), ParentProfile.phone.ilike(like),
        ))
    parents = query.order_by(User.created_at.desc(), ParentProfile.id.desc()).all()
    return [serialize_parent(p) for p in parents]


def _resolve_parent_login_id(raw_login_id: str | None, student_ids: list[int]) -> tuple[str, list[StudentProfile]]:
    students: list[StudentProfile] = []
    for sid in student_ids:
        student = db.session.get(StudentProfile, sid)
        if student is None:
            raise ApiError(404, f"Student {sid} not found.", "STUDENT_NOT_FOUND")
        if student not in students:
            students.append(student)
    if not students:
        raise ApiError(422, "At least one linked child (student_id / student_ids) is required for a parent account.", "VALIDATION_ERROR")
    students.sort(key=lambda s: s.roll_number)
    allowed = {f"parent@{s.roll_number}".lower() for s in students}
    if raw_login_id not in (None, ""):
        login_id = str(raw_login_id).strip().lower()
        if not PARENT_LOGIN_RE.match(login_id):
            raise ApiError(
                422, "Parent login ID must match the pattern parent@<STUDENT_ROLL_NUMBER> (e.g. parent@2300030001).",
                "INVALID_PARENT_LOGIN_ID",
            )
        if login_id not in allowed:
            raise ApiError(
                422, "Parent login ID must correspond to one of the student roll numbers linked to this parent.",
                "PARENT_LOGIN_ID_MISMATCH",
            )
    else:
        login_id = f"parent@{students[0].roll_number}".lower()
    if db.session.query(User.id).filter(func.lower(User.email) == login_id).first():
        raise ApiError(409, "A parent account already exists for this login ID.", "PARENT_LOGIN_ID_EXISTS")
    return login_id, students


def create_parent(admin_user: User, data: dict[str, Any]) -> dict[str, Any]:
    full_name = clean_string(data.get("full_name"), "full_name", min_len=2, max_len=150)
    raw_ids = data.get("student_ids")
    if raw_ids is None and data.get("student_id") not in (None, ""):
        raw_ids = [data.get("student_id")]
    if not isinstance(raw_ids, list) or not raw_ids:
        raise ApiError(422, "At least one linked child (student_ids) is required for a parent account.", "VALIDATION_ERROR", {"student_ids": "required"})
    student_ids = [validate_int(sid, "student_ids[]", minimum=1) for sid in raw_ids]
    login_id, students = _resolve_parent_login_id(data.get("login_id"), student_ids)
    phone = validate_phone(data.get("phone"), required=False)
    relationship = clean_string(data.get("relationship") or "Parent", "relationship", max_len=30) or "Parent"
    password_raw = data.get("password")
    if password_raw not in (None, ""):
        validate_password(password_raw)

    user, generated = create_user_directly(
        role_name="parent", email=login_id, full_name=full_name, password=password_raw or None,
    )
    parent = ParentProfile(user_id=user.id, phone=phone)
    db.session.add(parent)
    db.session.flush()
    for student in students:
        db.session.add(ParentStudentMapping(
            parent_id=parent.id, student_id=student.id, relationship=relationship, is_verified=True,
        ))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "Parent account creation conflicts with existing data.", "PARENT_CONFLICT")
    db.session.refresh(parent)
    return {
        "parent": serialize_parent(parent),
        "login_id": login_id,
        "generated_password": generated,
        "credentials_note": "The password is shown only once. Share it securely with the parent.",
        "invitation_alternative": "You can also create an invitation for the parent to register with their own password.",
    }


def update_parent(parent_id: int, data: dict[str, Any]) -> dict[str, Any]:
    parent = _get_parent(parent_id)
    user = parent.user
    if "full_name" in data and data.get("full_name") not in (None, ""):
        user.full_name = clean_string(data.get("full_name"), "full_name", min_len=2, max_len=150)
    if "phone" in data:
        parent.phone = validate_phone(data.get("phone"), required=False)
    if "is_active" in data:
        active = parse_bool(data.get("is_active"), True)
        user.is_active = active
        if not active:
            user.token_version = int(user.token_version or 0) + 1
    if "password" in data and data.get("password") not in (None, ""):
        user.password_hash = hash_password(validate_password(data.get("password")))
        user.token_version = int(user.token_version or 0) + 1
    db.session.commit()
    db.session.refresh(parent)
    return {"parent": serialize_parent(parent)}


def delete_parent(parent_id: int) -> None:
    parent = _get_parent(parent_id)
    user = parent.user
    try:
        if user is not None:
            db.session.delete(user)
        else:
            db.session.delete(parent)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "Parent account could not be deleted because related records depend on it.", "PARENT_DELETE_CONFLICT")


def reset_parent_password(parent_id: int) -> dict[str, Any]:
    from backend.utils.security import generate_password

    parent = _get_parent(parent_id)
    new_password = generate_password()
    parent.user.password_hash = hash_password(new_password)
    parent.user.token_version = int(parent.user.token_version or 0) + 1
    db.session.commit()
    return {
        "parent_id": parent.id, "login_id": parent.user.email, "email": parent.user.email,
        "generated_password": new_password,
        "credentials_note": "The new password is shown only once. Share it securely with the parent.",
    }


# ---------------------------------------------------------------------------
# Parent-student mappings
# ---------------------------------------------------------------------------
def list_mappings(parent_id: int | None = None, student_id: int | None = None) -> list[dict[str, Any]]:
    query = db.session.query(ParentStudentMapping)
    if parent_id:
        query = query.filter(ParentStudentMapping.parent_id == parent_id)
    if student_id:
        query = query.filter(ParentStudentMapping.student_id == student_id)
    rows = query.order_by(ParentStudentMapping.id.desc()).all()
    return [serialize_mapping(m) for m in rows]


def create_mapping(data: dict[str, Any]) -> dict[str, Any]:
    parent_id = validate_int(data.get("parent_id"), "parent_id", minimum=1)
    student_id = validate_int(data.get("student_id"), "student_id", minimum=1)
    relationship = clean_string(data.get("relationship") or "Parent", "relationship", max_len=30) or "Parent"
    _get_parent(parent_id)
    _get_student(student_id)
    existing = db.session.query(ParentStudentMapping).filter_by(parent_id=parent_id, student_id=student_id).first()
    if existing:
        raise ApiError(409, "This parent is already linked to this student.", "MAPPING_EXISTS")
    mapping = ParentStudentMapping(
        parent_id=parent_id, student_id=student_id, relationship=relationship,
        is_verified=parse_bool(data.get("is_verified"), True),
    )
    db.session.add(mapping)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "This parent-student mapping already exists.", "MAPPING_EXISTS")
    db.session.refresh(mapping)
    return serialize_mapping(mapping)


def update_mapping(mapping_id: int, data: dict[str, Any]) -> dict[str, Any]:
    mapping = db.session.get(ParentStudentMapping, mapping_id)
    if mapping is None:
        raise ApiError(404, "Parent-student mapping not found.", "MAPPING_NOT_FOUND")
    if "relationship" in data and data.get("relationship") not in (None, ""):
        mapping.relationship = clean_string(data.get("relationship"), "relationship", max_len=30)
    if "is_verified" in data:
        mapping.is_verified = parse_bool(data.get("is_verified"), mapping.is_verified)
    db.session.commit()
    db.session.refresh(mapping)
    return serialize_mapping(mapping)


def delete_mapping(mapping_id: int) -> None:
    mapping = db.session.get(ParentStudentMapping, mapping_id)
    if mapping is None:
        raise ApiError(404, "Parent-student mapping not found.", "MAPPING_NOT_FOUND")
    db.session.delete(mapping)
    db.session.commit()


# ---------------------------------------------------------------------------
# Parent invitations
# ---------------------------------------------------------------------------
def list_invitations(student_id: int | None = None) -> list[dict[str, Any]]:
    query = db.session.query(ParentInvitation)
    if student_id:
        query = query.filter(ParentInvitation.student_id == student_id)
    rows = query.order_by(ParentInvitation.created_at.desc(), ParentInvitation.id.desc()).all()
    return [serialize_invitation(i) for i in rows]


def create_invitation(admin_user: User, data: dict[str, Any]) -> dict[str, Any]:
    student_id = validate_int(data.get("student_id"), "student_id", minimum=1)
    email = validate_email(data.get("email"))
    expires_hours = validate_int(data.get("expires_hours") or 72, "expires_hours", minimum=1, maximum=720)
    student = _get_student(student_id)
    login_id = f"parent@{student.roll_number}".lower()
    if db.session.query(User.id).filter(func.lower(User.email) == login_id).first():
        raise ApiError(
            409, "A parent account already exists for this student's login ID. You can reset that parent's password or link another parent directly.",
            "PARENT_LOGIN_ID_EXISTS",
        )
    code = generate_invitation_code()
    invitation = ParentInvitation(
        student_id=student.id, email=email, code_hash=hash_invitation_code(code),
        expires_at=_now() + timedelta(hours=expires_hours), created_by=admin_user.id,
    )
    db.session.add(invitation)
    db.session.commit()
    db.session.refresh(invitation)
    payload = serialize_invitation(invitation)
    payload.update({
        "invitation_code": code,
        "login_id": login_id,
        "register_path": "/parent/register",
        "code_note": "The invitation code is shown only once. It is stored as a SHA-256 hash and expires automatically.",
    })
    return payload


def delete_invitation(invitation_id: int) -> None:
    invitation = db.session.get(ParentInvitation, invitation_id)
    if invitation is None:
        raise ApiError(404, "Invitation not found.", "INVITATION_NOT_FOUND")
    db.session.delete(invitation)
    db.session.commit()


# ---------------------------------------------------------------------------
# Admin broadcast notifications
# ---------------------------------------------------------------------------
def send_admin_notification(data: dict[str, Any]) -> dict[str, Any]:
    from backend.database.models import Notification, ROLE_PARENT, ROLE_STUDENT

    title = clean_string(data.get("title"), "title", min_len=2, max_len=200)
    message = clean_string(data.get("message"), "message", min_len=2, max_len=2000)
    category = clean_string(data.get("category") or "general", "category", max_len=30) or "general"
    severity = clean_string(data.get("severity") or "info", "severity", max_len=20) or "info"
    if severity not in ("info", "warning", "success", "danger"):
        severity = "info"
    related_student_id = data.get("related_student_id")
    if related_student_id not in (None, ""):
        related_student_id = validate_int(related_student_id, "related_student_id", minimum=1)
        _get_student(related_student_id)
    else:
        related_student_id = None

    recipients: list[User] = []
    if data.get("user_id") not in (None, ""):
        user = db.session.get(User, validate_int(data.get("user_id"), "user_id", minimum=1))
        if user is None:
            raise ApiError(404, "User not found.", "USER_NOT_FOUND")
        recipients = [user]
    else:
        target_role = str(data.get("target_role") or "student").strip().lower()
        if target_role not in ("student", "parent", "all"):
            raise ApiError(422, "'target_role' must be student, parent or all.", "VALIDATION_ERROR")
        query = db.session.query(User).join(Role, User.role_id == Role.id).filter(User.is_active.is_(True))
        if target_role == "all":
            query = query.filter(Role.name.in_([ROLE_STUDENT, ROLE_PARENT]))
        else:
            query = query.filter(Role.name == target_role)
        recipients = query.all()

    for user in recipients:
        meta = {"category": category, "severity": severity, "related_student_id": related_student_id}
        db.session.add(Notification(user_id=user.id, title=title, message=message, **meta))
    db.session.commit()
    return {"notified_count": len(recipients), "target_role": data.get("target_role") or "custom", "title": title}


__all__ = [
    "list_users", "get_admin_dashboard", "get_admin_profile", "list_roster", "create_roster",
    "update_roster", "delete_roster", "list_students", "get_student_detail", "create_student",
    "update_student", "delete_student", "reset_student_password", "list_parents", "create_parent",
    "update_parent", "delete_parent", "reset_parent_password", "list_mappings", "create_mapping",
    "update_mapping", "delete_mapping", "list_invitations", "create_invitation", "delete_invitation",
    "send_admin_notification",
]
