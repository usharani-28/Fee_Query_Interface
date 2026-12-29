"""Authentication and account services.

Registration rules:
  * Students self-register at /api/auth/register. Academic details are verified
    against the administrator-managed `student_roster` table before an active
    account is created (no unverified self-declared student accounts).
  * Parents do NOT get open self-registration. An administrator creates a parent
    account directly or issues a one-time, expiring invitation code bound to a
    student's roll number and the parent's email. Parents then register at
    /api/parent/register with login ID `parent@<STUDENT_ROLL_NUMBER>`.
  * Administrators are never publicly registerable. They are created only by
    the secure local CLI (`python run.py create-admin`) or by seeding demo data.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from backend.database.db_connection import db
from backend.database.models import (
    AdminProfile, ParentInvitation, ParentProfile, ParentStudentMapping, Role, StudentProfile,
    StudentRoster, User,
)
from backend.services.serializers import serialize_student, serialize_user
from backend.utils.errors import ApiError
from backend.utils.security import (
    create_access_token, generate_password, hash_invitation_code, hash_password, revoke_user_tokens,
    verify_password,
)
from backend.utils.validators import (
    clean_string, require_fields, validate_academic_year, validate_email, validate_int, validate_password,
    validate_phone, validate_roll_number, validate_semester, validate_year_of_study,
)

PARENT_LOGIN_RE = re.compile(r"^parent@([A-Za-z0-9]{4,30})$", re.IGNORECASE)
GENERIC_LOGIN_ERROR = "Invalid login ID / email or password."


# ---------------------------------------------------------------------------
# Role helpers
# ---------------------------------------------------------------------------
def ensure_roles() -> dict[str, Role]:
    roles: dict[str, Role] = {}
    for name, description in (
        ("student", "Student account: own fee records, payments, chat, notifications"),
        ("parent", "Parent/guardian account: linked children's fee records only"),
        ("admin", "Fee-office administrator: fee data, documents, users, analytics"),
    ):
        role = db.session.query(Role).filter(Role.name == name).first()
        if role is None:
            role = Role(name=name, description=description)
            db.session.add(role)
            db.session.flush()
        roles[name] = role
    return roles


def get_role(name: str) -> Role:
    role = db.session.query(Role).filter(Role.name == name).first()
    if role is None:
        role = ensure_roles()[name]
    return role


# ---------------------------------------------------------------------------
# Payload builders
# ---------------------------------------------------------------------------
def user_payload(user: User) -> dict:
    data = serialize_user(user)
    if user.role_name == "student" and user.student_profile is not None:
        data["student_profile"] = serialize_student(user.student_profile)
        data["phone"] = user.student_profile.phone
        data["login_id"] = user.email
    elif user.role_name == "parent" and user.parent_profile is not None:
        parent = user.parent_profile
        students = [link.student for link in parent.student_links if link.student is not None]
        data["parent_profile"] = {"id": parent.id, "phone": parent.phone, "login_id": user.email}
        data["phone"] = parent.phone
        data["login_id"] = user.email
        data["linked_students"] = [serialize_student(s) for s in sorted(students, key=lambda s: s.roll_number)]
    elif user.role_name == "admin" and user.admin_profile is not None:
        data["admin_profile"] = {
            "id": user.admin_profile.id, "designation": user.admin_profile.designation,
            "phone": user.admin_profile.phone,
        }
        data["phone"] = user.admin_profile.phone
        data["login_id"] = user.email
    return data


def _auth_payload(user: User) -> dict:
    token, expires_at = create_access_token(user)
    return {
        "token": token,
        "token_type": "Bearer",
        "expires_at": expires_at.isoformat(),
        "user": user_payload(user),
    }


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _touch_login(user: User) -> None:
    user.last_login_at = _now()


# ---------------------------------------------------------------------------
# Student registration & login
# ---------------------------------------------------------------------------
def register_student(data: dict) -> dict:
    require_fields(data, ["full_name", "roll_number", "email", "password", "department", "academic_year",
                          "year_of_study", "semester"])
    full_name = clean_string(data.get("full_name"), "full_name", min_len=2, max_len=150)
    roll = validate_roll_number(data.get("roll_number"))
    email = validate_email(data.get("email"))
    password = validate_password(data.get("password"))
    department = clean_string(data.get("department"), "department", min_len=2, max_len=100)
    academic_year = validate_academic_year(data.get("academic_year"))
    year_of_study = validate_year_of_study(data.get("year_of_study"))
    semester = validate_semester(data.get("semester"))
    phone = validate_phone(data.get("phone"), required=False)

    roster = db.session.query(StudentRoster).filter(StudentRoster.roll_number == roll).first()
    if roster is None:
        raise ApiError(
            403,
            "Your student details could not be verified against the institutional roster. "
            "Please contact the college administration to have your roll number added.",
            "ROSTER_NOT_FOUND",
        )
    if roster.is_registered or db.session.query(StudentProfile).filter(StudentProfile.roll_number == roll).first():
        raise ApiError(409, "An account has already been registered for this roll number.", "ROLL_ALREADY_REGISTERED")
    mismatch = (
        roster.department.strip().lower() != department.lower()
        or roster.academic_year != academic_year
        or int(roster.year_of_study) != year_of_study
        or int(roster.semester) != semester
    )
    if mismatch:
        raise ApiError(
            403,
            "The academic details you entered do not match the institutional roster for this roll number.",
            "ROSTER_MISMATCH",
        )
    if db.session.query(User.id).filter(func.lower(User.email) == email).first():
        raise ApiError(409, "An account with this email already exists. Please log in instead.", "EMAIL_EXISTS")

    roles = ensure_roles()
    user = User(email=email, password_hash=hash_password(password), role_id=roles["student"].id,
                full_name=full_name, is_active=True)
    db.session.add(user)
    db.session.flush()
    profile = StudentProfile(
        user_id=user.id, roll_number=roster.roll_number, department=roster.department,
        academic_year=roster.academic_year, year_of_study=roster.year_of_study,
        semester=roster.semester, phone=phone, roster_id=roster.id,
    )
    db.session.add(profile)
    roster.is_registered = True
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "Registration conflicts with an existing account. Please log in instead.", "REGISTRATION_CONFLICT")
    db.session.refresh(user)
    return _auth_payload(user)


def login(data: dict, *, required_role: str | None = None) -> dict:
    identifier_raw = data.get("email") or data.get("login_id") or data.get("identifier")
    password = data.get("password")
    if not identifier_raw or not isinstance(password, str) or not password:
        raise ApiError(422, "Both login ID / email and password are required.", "VALIDATION_ERROR")
    identifier = str(identifier_raw).strip().lower()
    user = db.session.query(User).filter(func.lower(User.email) == identifier).first()
    if user is None or not verify_password(user.password_hash, password):
        raise ApiError(401, GENERIC_LOGIN_ERROR, "INVALID_CREDENTIALS")
    if required_role is not None and user.role_name != required_role:
        # Do not reveal whether credentials were valid for another role.
        raise ApiError(401, GENERIC_LOGIN_ERROR, "INVALID_CREDENTIALS")
    if not user.is_active:
        raise ApiError(403, "Your account has been deactivated. Please contact the administrator.", "ACCOUNT_INACTIVE")
    _touch_login(user)
    db.session.commit()
    db.session.refresh(user)
    return _auth_payload(user)


# ---------------------------------------------------------------------------
# Parent invitation-based registration
# ---------------------------------------------------------------------------
def _invitation_error() -> ApiError:
    return ApiError(
        400,
        "Invalid or expired parent invitation. Please ask the administrator for a new invitation.",
        "INVALID_INVITATION",
    )


def validate_invitation(login_id: str, email: str) -> ParentInvitation:
    login_id = (login_id or "").strip().lower()
    match = PARENT_LOGIN_RE.match(login_id)
    if not match:
        raise _invitation_error()
    email = validate_email(email, "email") if email else ""
    roll = match.group(1).upper()
    student = db.session.query(StudentProfile).filter(StudentProfile.roll_number == roll).first()
    if student is None:
        raise _invitation_error()
    invitation = (
        db.session.query(ParentInvitation)
        .filter(
            ParentInvitation.student_id == student.id,
            func.lower(ParentInvitation.email) == email.lower(),
            ParentInvitation.used_at.is_(None),
        )
        .order_by(ParentInvitation.created_at.desc(), ParentInvitation.id.desc())
        .first()
    )
    if invitation is None:
        raise _invitation_error()
    expires = invitation.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < _now():
        raise _invitation_error()
    return invitation


def invitation_info(login_id: str, email: str, code: str) -> dict:
    try:
        invitation = validate_invitation(login_id, email)
    except ApiError:
        raise _invitation_error()
    if not code or hash_invitation_code(code) != invitation.code_hash:
        raise _invitation_error()
    student = invitation.student
    return {
        "valid": True,
        "login_id": (login_id or "").strip().lower(),
        "email": invitation.email,
        "roll_number": student.roll_number if student else "",
        "expires_at": invitation.expires_at.isoformat() if invitation.expires_at else None,
        "note": "Create your parent account with this invitation code before it expires.",
    }


def register_parent(data: dict) -> dict:
    require_fields(data, ["login_id", "email", "password", "invitation_code", "full_name"])
    login_id = str(data.get("login_id") or "").strip().lower()
    full_name = clean_string(data.get("full_name"), "full_name", min_len=2, max_len=150)
    try:
        email = validate_email(data.get("email"))
    except ApiError:
        raise _invitation_error()
    password = validate_password(data.get("password"))
    code = str(data.get("invitation_code") or "").strip()
    invitation = validate_invitation(login_id, email)
    if not code or hash_invitation_code(code) != invitation.code_hash:
        raise _invitation_error()
    if db.session.query(User.id).filter(func.lower(User.email) == login_id).first():
        raise ApiError(
            409,
            "A parent account already exists for this login ID. Please log in with your password.",
            "PARENT_LOGIN_ID_EXISTS",
        )
    roles = ensure_roles()
    user = User(email=login_id, password_hash=hash_password(password), role_id=roles["parent"].id,
                full_name=full_name, is_active=True)
    db.session.add(user)
    db.session.flush()
    parent = ParentProfile(user_id=user.id, phone=validate_phone(data.get("phone"), required=False))
    db.session.add(parent)
    db.session.flush()
    db.session.add(ParentStudentMapping(parent_id=parent.id, student_id=invitation.student_id,
                                        relationship="Parent", is_verified=True))
    invitation.used_at = _now()
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "Parent registration conflicted with existing data. Please contact the administrator.",
                       "REGISTRATION_CONFLICT")
    db.session.refresh(user)
    return _auth_payload(user)


# ---------------------------------------------------------------------------
# Logout, profile, password
# ---------------------------------------------------------------------------
def logout(user: User) -> None:
    revoke_user_tokens(user)
    db.session.commit()


def update_profile(user: User, data: dict) -> dict:
    if "full_name" in data and data.get("full_name") not in (None, ""):
        user.full_name = clean_string(data.get("full_name"), "full_name", min_len=2, max_len=150)
    phone = validate_phone(data.get("phone"), required=False) if "phone" in data else None
    if user.role_name == "student" and user.student_profile:
        if "phone" in data:
            user.student_profile.phone = phone
    elif user.role_name == "parent" and user.parent_profile:
        if "phone" in data:
            user.parent_profile.phone = phone
    elif user.role_name == "admin":
        if user.admin_profile is None:
            user.admin_profile = AdminProfile(user_id=user.id, designation="Fee Administrator")
            db.session.add(user.admin_profile)
        if "phone" in data:
            user.admin_profile.phone = phone
        if data.get("designation"):
            user.admin_profile.designation = clean_string(data.get("designation"), "designation", max_len=100)
    user.updated_at = _now()
    db.session.commit()
    db.session.refresh(user)
    return user_payload(user)


def change_password(user: User, data: dict) -> dict:
    current = data.get("current_password")
    new = data.get("new_password") or data.get("password")
    if not isinstance(current, str) or not current:
        raise ApiError(422, "'current_password' is required.", "VALIDATION_ERROR")
    password = validate_password(new, "new_password")
    if not verify_password(user.password_hash, current):
        raise ApiError(400, "Current password is incorrect.", "INVALID_CURRENT_PASSWORD")
    if verify_password(user.password_hash, password):
        raise ApiError(422, "New password must be different from the current password.", "PASSWORD_REUSED")
    user.password_hash = hash_password(password)
    revoke_user_tokens(user)  # invalidate all existing sessions
    db.session.commit()
    db.session.refresh(user)
    payload = _auth_payload(user)  # fresh token for the caller
    payload["message"] = "Password changed. Other sessions have been signed out."
    return payload


def create_user_directly(*, role_name: str, email: str, full_name: str, password: str | None = None) -> tuple[User, str | None]:
    """Create a user account directly (admin CLI, admin-created parents, admin-created students)."""
    roles = ensure_roles()
    if role_name not in roles:
        raise ApiError(422, f"Unknown role '{role_name}'.", "VALIDATION_ERROR")
    generated = None
    if password is None or password == "":
        generated = generate_password()
        password = generated
    else:
        password = validate_password(password)
    # Parent login IDs use the institutional format parent@<ROLL_NUMBER>
    # (for example parent@2300030001). That is an internal login identifier,
    # not an internet email address, so it must not be rejected by the email
    # syntax check used for real email addresses.
    normalized_email = str(email or "").strip().lower()
    if role_name == "parent" and PARENT_LOGIN_RE.match(normalized_email):
        email = normalized_email
    else:
        email = validate_email(email)
    full_name = clean_string(full_name, "full_name", min_len=2, max_len=150)
    if db.session.query(User.id).filter(func.lower(User.email) == email).first():
        raise ApiError(409, "An account with this email already exists.", "EMAIL_EXISTS")
    user = User(email=email, password_hash=hash_password(password), role_id=roles[role_name].id,
                full_name=full_name, is_active=True)
    db.session.add(user)
    db.session.flush()
    return user, generated


__all__ = [
    "ensure_roles", "get_role", "user_payload", "register_student", "login", "validate_invitation",
    "invitation_info", "register_parent", "logout", "update_profile", "change_password",
    "create_user_directly", "PARENT_LOGIN_RE",
]
