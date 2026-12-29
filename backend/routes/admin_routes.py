"""Administrator endpoints: /api/admin/* (never publicly registerable)."""
from __future__ import annotations

from flask import Blueprint, g, request

from backend.database.db_connection import db
from backend.database.models import ParentProfile
from backend.services import admin_service, analytics_service, auth_service, document_service
from backend.services.serializers import serialize_parent
from backend.utils.auth import admin_required
from backend.utils.errors import ApiError, success
from backend.utils.rate_limit import rate_limit
from backend.utils.validators import get_json_body, validate_int

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def _optional_int(value, field: str):
    if value in (None, ""):
        return None
    return validate_int(value, field, minimum=1)


# ---------------------------------------------------------------------------
# Login (admin role only; no public admin registration endpoint exists)
# ---------------------------------------------------------------------------
@admin_bp.post("/login")
@rate_limit(8, 60, "admin-login")
def login():
    payload = auth_service.login(get_json_body(), required_role="admin")
    return success(payload, "Administrator logged in successfully.")


# ---------------------------------------------------------------------------
# Dashboard / analytics / profile
# ---------------------------------------------------------------------------
@admin_bp.get("/dashboard")
@admin_required
def dashboard():
    return success(admin_service.get_admin_dashboard())


@admin_bp.get("/analytics")
@admin_required
def analytics():
    return success(analytics_service.get_analytics())


@admin_bp.get("/pipeline/status")
@admin_required
def pipeline_status():
    return success(document_service.pipeline_status())


@admin_bp.get("/profile")
@admin_required
def profile():
    return success(admin_service.get_admin_profile(g.current_user))


@admin_bp.put("/profile")
@admin_required
def update_profile():
    user = g.current_user
    payload = auth_service.update_profile(user, get_json_body())
    return success({"user": payload}, "Profile updated successfully.")


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
@admin_bp.get("/users")
@admin_required
def users():
    role = (request.args.get("role") or "").strip().lower() or None
    if role and role not in ("student", "parent", "admin"):
        raise ApiError(422, "'role' must be student, parent or admin.", "VALIDATION_ERROR")
    return success({"users": admin_service.list_users(role=role, search=request.args.get("search"))})


# ---------------------------------------------------------------------------
# Student roster (pre-authorized academic details for registration)
# ---------------------------------------------------------------------------
@admin_bp.get("/roster")
@admin_required
def roster_list():
    return success({"roster": admin_service.list_roster(search=request.args.get("search"))})


@admin_bp.post("/roster")
@admin_required
def roster_create():
    return success({"roster_entry": admin_service.create_roster(g.current_user, get_json_body())},
                   "Roster entry created.", 201)


@admin_bp.put("/roster/<int:entry_id>")
@admin_required
def roster_update(entry_id: int):
    return success({"roster_entry": admin_service.update_roster(entry_id, get_json_body())}, "Roster entry updated.")


@admin_bp.delete("/roster/<int:entry_id>")
@admin_required
def roster_delete(entry_id: int):
    admin_service.delete_roster(entry_id)
    return success(None, "Roster entry deleted.")


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------
@admin_bp.get("/students")
@admin_required
def students_list():
    search = request.args.get("search")
    return success({"students": admin_service.list_students(search=search)})


@admin_bp.post("/students")
@admin_required
def students_create():
    result = admin_service.create_student(g.current_user, get_json_body())
    return success(result, "Student account created.", 201)


@admin_bp.get("/students/<int:student_id>")
@admin_required
def students_detail(student_id: int):
    return success(admin_service.get_student_detail(student_id))


@admin_bp.put("/students/<int:student_id>")
@admin_required
def students_update(student_id: int):
    return success(admin_service.update_student(student_id, get_json_body()), "Student updated.")


@admin_bp.delete("/students/<int:student_id>")
@admin_required
def students_delete(student_id: int):
    admin_service.delete_student(student_id)
    return success(None, "Student account deleted.")


@admin_bp.post("/students/<int:student_id>/reset-password")
@admin_required
def students_reset_password(student_id: int):
    result = admin_service.reset_student_password(student_id)
    return success(result, "Student password reset. The new password is shown once.")


# ---------------------------------------------------------------------------
# Parents
# ---------------------------------------------------------------------------
@admin_bp.get("/parents")
@admin_required
def parents_list():
    return success({"parents": admin_service.list_parents(search=request.args.get("search"))})


@admin_bp.post("/parents")
@admin_required
def parents_create():
    result = admin_service.create_parent(g.current_user, get_json_body())
    return success(result, "Parent account created.", 201)


@admin_bp.get("/parents/<int:parent_id>")
@admin_required
def parents_detail(parent_id: int):
    parent = db.session.get(ParentProfile, parent_id)
    if parent is None:
        raise ApiError(404, "Parent account not found.", "PARENT_NOT_FOUND")
    return success({
        "parent": serialize_parent(parent),
        "mappings": admin_service.list_mappings(parent_id=parent_id),
    })


@admin_bp.put("/parents/<int:parent_id>")
@admin_required
def parents_update(parent_id: int):
    return success(admin_service.update_parent(parent_id, get_json_body()), "Parent account updated.")


@admin_bp.delete("/parents/<int:parent_id>")
@admin_required
def parents_delete(parent_id: int):
    admin_service.delete_parent(parent_id)
    return success(None, "Parent account deleted.")


@admin_bp.post("/parents/<int:parent_id>/reset-password")
@admin_required
def parents_reset_password(parent_id: int):
    result = admin_service.reset_parent_password(parent_id)
    return success(result, "Parent password reset. The new password is shown once.")


# ---------------------------------------------------------------------------
# Parent-student mapping
# ---------------------------------------------------------------------------
@admin_bp.get("/parent-student-mapping")
@admin_required
def mappings_list():
    parent_id = _optional_int(request.args.get("parent_id"), "parent_id")
    student_id = _optional_int(request.args.get("student_id"), "student_id")
    return success({"mappings": admin_service.list_mappings(parent_id=parent_id, student_id=student_id)})


@admin_bp.post("/parent-student-mapping")
@admin_required
def mappings_create():
    return success({"mapping": admin_service.create_mapping(get_json_body())}, "Parent-student mapping created.", 201)


@admin_bp.put("/parent-student-mapping/<int:mapping_id>")
@admin_required
def mappings_update(mapping_id: int):
    return success({"mapping": admin_service.update_mapping(mapping_id, get_json_body())}, "Mapping updated.")


@admin_bp.delete("/parent-student-mapping/<int:mapping_id>")
@admin_required
def mappings_delete(mapping_id: int):
    admin_service.delete_mapping(mapping_id)
    return success(None, "Parent-student mapping deleted.")


# ---------------------------------------------------------------------------
# Parent invitations (invite-only parent registration)
# ---------------------------------------------------------------------------
@admin_bp.get("/parent-invitations")
@admin_required
def invitations_list():
    student_id = _optional_int(request.args.get("student_id"), "student_id")
    return success({"invitations": admin_service.list_invitations(student_id=student_id)})


@admin_bp.post("/parent-invitations")
@admin_required
def invitations_create():
    result = admin_service.create_invitation(g.current_user, get_json_body())
    return success(result, "Parent invitation created. The invitation code is shown only once.", 201)


@admin_bp.delete("/parent-invitations/<int:invitation_id>")
@admin_required
def invitations_delete(invitation_id: int):
    admin_service.delete_invitation(invitation_id)
    return success(None, "Invitation deleted.")


# ---------------------------------------------------------------------------
# Broadcast in-app notifications
# ---------------------------------------------------------------------------
@admin_bp.post("/notifications")
@admin_required
def notifications_send():
    result = admin_service.send_admin_notification(get_json_body())
    return success(result, f"Notification sent to {result['notified_count']} account(s).", 201)


__all__ = ["admin_bp"]
