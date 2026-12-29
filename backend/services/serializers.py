"""JSON serializers shared by routes and services."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any


def iso(value: datetime | date | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    return value.isoformat()


def money(value: Decimal | float | int | None) -> float:
    if value is None:
        return 0.0
    return round(float(value), 2)


def serialize_user(user) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role_name,
        "is_active": bool(user.is_active),
        "created_at": iso(user.created_at),
        "last_login_at": iso(user.last_login_at),
    }


def serialize_student(student, *, include_fee: bool = False) -> dict[str, Any]:
    user = student.user
    data: dict[str, Any] = {
        "id": student.id,
        "user_id": student.user_id,
        "roll_number": student.roll_number,
        "full_name": user.full_name if user else "",
        "email": user.email if user else "",
        "department": student.department,
        "academic_year": student.academic_year,
        "year_of_study": student.year_of_study,
        "semester": student.semester,
        "phone": student.phone,
        "is_active": bool(user.is_active) if user else False,
        "created_at": iso(student.created_at),
        "parent_login_id": f"parent@{student.roll_number}",
    }
    if include_fee:
        from backend.services.fee_service import compute_fee_summary

        summary = compute_fee_summary(student)
        data["fee_summary"] = summary
    return data


def serialize_parent(parent) -> dict[str, Any]:
    user = parent.user
    students = [link.student for link in parent.student_links if link.student is not None]
    return {
        "id": parent.id,
        "user_id": parent.user_id,
        "login_id": f"parent@{students[0].roll_number}" if len(students) == 1 else (user.email if user else ""),
        "email": user.email if user else "",
        "full_name": user.full_name if user else "",
        "phone": parent.phone,
        "is_active": bool(user.is_active) if user else False,
        "created_at": iso(parent.created_at),
        "linked_students": [
            {
                "student_id": link.student_id, "roll_number": link.student.roll_number,
                "full_name": link.student.user.full_name if link.student.user else "",
                "relationship": link.relationship, "is_verified": bool(link.is_verified),
                "mapping_id": link.id,
            }
            for link in parent.student_links if link.student is not None
        ],
    }


def serialize_mapping(mapping) -> dict[str, Any]:
    student = mapping.student
    parent = mapping.parent
    return {
        "id": mapping.id,
        "parent_id": mapping.parent_id,
        "student_id": mapping.student_id,
        "relationship": mapping.relationship,
        "is_verified": bool(mapping.is_verified),
        "created_at": iso(mapping.created_at),
        "parent_name": parent.user.full_name if parent and parent.user else "",
        "parent_email": parent.user.email if parent and parent.user else "",
        "student_name": student.user.full_name if student and student.user else "",
        "student_roll_number": student.roll_number if student else "",
        "student_department": student.department if student else "",
    }


def serialize_invitation(invitation) -> dict[str, Any]:
    student = invitation.student
    now = datetime.now(timezone.utc)
    expires = invitation.expires_at
    if expires and expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return {
        "id": invitation.id,
        "student_id": invitation.student_id,
        "student_roll_number": student.roll_number if student else "",
        "student_name": student.user.full_name if student and student.user else "",
        "email": invitation.email,
        "expires_at": iso(invitation.expires_at),
        "used_at": iso(invitation.used_at),
        "created_at": iso(invitation.created_at),
        "is_expired": bool(expires and expires < now),
        "is_active": bool(invitation.used_at is None and expires and expires >= now),
    }


def serialize_roster(entry) -> dict[str, Any]:
    return {
        "id": entry.id,
        "roll_number": entry.roll_number,
        "full_name": entry.full_name,
        "email": entry.email,
        "department": entry.department,
        "academic_year": entry.academic_year,
        "year_of_study": entry.year_of_study,
        "semester": entry.semester,
        "is_registered": bool(entry.is_registered),
        "created_at": iso(entry.created_at),
    }


def serialize_notification(notification) -> dict[str, Any]:
    return {
        "id": notification.id,
        "title": notification.title,
        "message": notification.message,
        "category": notification.category,
        "severity": notification.severity,
        "is_read": bool(notification.is_read),
        "related_student_id": notification.related_student_id,
        "created_at": iso(notification.created_at),
    }
