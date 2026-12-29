"""Role and relationship based access control.

Students can only read their own records.
Parents can only read records of students linked to them via verified
parent_student_mapping rows. Requests for any other student are rejected with
403 without revealing whether that student exists.
"""
from __future__ import annotations

from backend.database.db_connection import db
from backend.database.models import (
    ParentProfile, ParentStudentMapping, ROLE_PARENT, ROLE_STUDENT, StudentProfile,
)
from backend.utils.errors import ApiError


def get_student_profile(user) -> StudentProfile:
    if user.role_name != ROLE_STUDENT or user.student_profile is None:
        raise ApiError(403, "This resource is available to students only.", "FORBIDDEN")
    return user.student_profile


def get_parent_profile(user) -> ParentProfile:
    if user.role_name != ROLE_PARENT or user.parent_profile is None:
        raise ApiError(403, "This resource is available to parents only.", "FORBIDDEN")
    return user.parent_profile


def get_linked_students(parent: ParentProfile) -> list[StudentProfile]:
    rows = (
        db.session.query(StudentProfile)
        .join(ParentStudentMapping, ParentStudentMapping.student_id == StudentProfile.id)
        .filter(ParentStudentMapping.parent_id == parent.id, ParentStudentMapping.is_verified.is_(True))
        .order_by(StudentProfile.roll_number)
        .all()
    )
    return rows


def parent_has_student(parent: ParentProfile, student_id: int) -> bool:
    exists = (
        db.session.query(ParentStudentMapping.id)
        .filter(
            ParentStudentMapping.parent_id == parent.id,
            ParentStudentMapping.student_id == student_id,
            ParentStudentMapping.is_verified.is_(True),
        )
        .first()
    )
    return exists is not None


def resolve_parent_student(parent: ParentProfile, requested_student_id=None) -> StudentProfile:
    """Resolve and authorize the child a parent wants to view/ask about.

    - No student_id and exactly one linked child -> that child.
    - No student_id and several linked children -> 400 STUDENT_SELECTION_REQUIRED.
    - student_id that is not linked to this parent -> 403 STUDENT_ACCESS_DENIED.
    """
    linked = get_linked_students(parent)
    if not linked:
        raise ApiError(404, "No linked student records were found for your parent account. Please contact the administrator.", "NO_LINKED_STUDENTS")
    if requested_student_id in (None, ""):
        if len(linked) == 1:
            return linked[0]
        raise ApiError(
            400, "Please select which linked child you want to view (student_id is required).",
            "STUDENT_SELECTION_REQUIRED",
            {"students": [{"id": s.id, "roll_number": s.roll_number, "full_name": s.user.full_name} for s in linked]},
        )
    try:
        sid = int(requested_student_id)
    except (TypeError, ValueError):
        raise ApiError(422, "'student_id' must be an integer.", "VALIDATION_ERROR", {"student_id": "invalid"})
    for student in linked:
        if student.id == sid:
            return student
    raise ApiError(403, "You are not authorized to access this student's records.", "STUDENT_ACCESS_DENIED")


def get_student_by_roll(roll_number: str) -> StudentProfile | None:
    return db.session.query(StudentProfile).filter(StudentProfile.roll_number == roll_number.strip().upper()).first()
