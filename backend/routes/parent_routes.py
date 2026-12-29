"""Parent endpoints: /api/parent/*.

Every student-scoped endpoint resolves the requested student through
`resolve_parent_student`, which only allows verified parent_student_mapping rows
belonging to the authenticated parent. Requests for unlinked students get 403.
"""
from __future__ import annotations

import io

from flask import Blueprint, g, request, send_file

from backend.controllers import chat_controller
from backend.database.db_connection import db
from backend.database.models import FeePayment
from backend.services import auth_service, notification_service
from backend.services.access_control import (
    get_linked_students, get_parent_profile, resolve_parent_student,
)
from backend.services.fee_service import PAID_STATUSES, compute_fee_summary, get_student_payments, payment_to_dict
from backend.services.receipt_service import get_or_create_receipt_file
from backend.services.response_service import suggested_questions
from backend.services.serializers import serialize_student, serialize_user
from backend.utils.auth import parent_required
from backend.utils.errors import ApiError, success
from backend.utils.rate_limit import rate_limit
from backend.utils.validators import get_json_body

parent_bp = Blueprint("parent", __name__, url_prefix="/api/parent")


# ---------------------------------------------------------------------------
# Public parent auth (invitation-only registration; login ID parent@<ROLL>)
# ---------------------------------------------------------------------------
@parent_bp.post("/login")
@rate_limit(15, 60, "parent-login")
def login():
    payload = auth_service.login(get_json_body(), required_role="parent")
    return success(payload, "Logged in successfully.")


@parent_bp.post("/invitation-info")
@rate_limit(20, 60, "parent-invitation-info")
def invitation_info():
    data = get_json_body()
    payload = auth_service.invitation_info(
        str(data.get("login_id") or "").strip(),
        str(data.get("email") or "").strip(),
        str(data.get("invitation_code") or "").strip(),
    )
    return success(payload)


@parent_bp.post("/register")
@rate_limit(10, 60, "parent-register")
def register():
    payload = auth_service.register_parent(get_json_body())
    return success(payload, "Parent account created successfully.", 201)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _parent(user):
    return get_parent_profile(user)


def _selected_student(user, raw_student_id):
    return resolve_parent_student(_parent(user), raw_student_id)


def _parent_payment_dict(payment: FeePayment) -> dict:
    data = payment_to_dict(payment)
    if data.get("receipt"):
        data["receipt"]["download_url"] = f"/api/parent/receipts/{data['receipt']['id']}"
    return data


def _linked_students_payload(parent) -> list[dict]:
    return [serialize_student(s) for s in get_linked_students(parent)]


def _parent_context(user) -> dict:
    parent = _parent(user)
    return {
        "account": serialize_user(user),
        "parent_profile": {"id": parent.id, "phone": parent.phone, "login_id": user.email},
        "students": _linked_students_payload(parent),
    }


# ---------------------------------------------------------------------------
# Dashboard / profile
# ---------------------------------------------------------------------------
@parent_bp.get("/dashboard")
@parent_required
def dashboard():
    user = g.current_user
    parent = _parent(user)
    selected_id = request.args.get("student_id")
    if selected_id in (None, "") and len(get_linked_students(parent)) > 1:
        # Let the client choose one child; never mix children's records in one summary.
        return success({
            "needs_student_selection": True,
            "students": _linked_students_payload(parent),
            "summary": None,
            "note": "Select a linked child to view their fee summary.",
        })
    student = resolve_parent_student(parent, selected_id)
    summary = compute_fee_summary(student)
    payments = [p for p in get_student_payments(student.id) if p.status in PAID_STATUSES]
    return success({
        "needs_student_selection": False,
        "account": serialize_user(user),
        "selected_student_id": student.id,
        "student": serialize_student(student),
        "students": _linked_students_payload(parent),
        "summary": summary,
        "recent_payments": [_parent_payment_dict(p) for p in payments[:4]],
        "payments_count": summary["payments_count"],
        "notifications": notification_service.list_notifications(user.id, limit=5),
        "unread_count": notification_service.unread_count(user.id),
        "suggested_questions": suggested_questions("en"),
        "note": summary["note"],
    })


@parent_bp.get("/profile")
@parent_required
def get_profile():
    return success(_parent_context(g.current_user))


@parent_bp.put("/profile")
@parent_required
def update_profile():
    user = g.current_user
    payload = auth_service.update_profile(user, get_json_body())
    return success({"user": payload}, "Profile updated successfully.")


# ---------------------------------------------------------------------------
# Linked students (strict ownership checks)
# ---------------------------------------------------------------------------
@parent_bp.get("/students")
@parent_required
def students():
    user = g.current_user
    parent = _parent(user)
    return success({
        "students": _linked_students_payload(parent),
        "total": len(get_linked_students(parent)),
        "note": "Only students linked to your parent account by the administrator are shown.",
    })


@parent_bp.get("/students/<int:student_id>")
@parent_required
def student_detail(student_id: int):
    user = g.current_user
    student = resolve_parent_student(_parent(user), student_id)
    summary = compute_fee_summary(student)
    return success({
        "student": serialize_student(student),
        "summary": summary,
        "linked_students": _linked_students_payload(_parent(user)),
        "note": summary["note"],
    })


@parent_bp.get("/fees")
@parent_required
def fees():
    user = g.current_user
    student = _selected_student(user, request.args.get("student_id"))
    summary = compute_fee_summary(student)
    return success({
        "student": serialize_student(student),
        "students": _linked_students_payload(_parent(user)),
        "summary": summary,
        "fee_structures": summary["structures"],
        "note": summary["note"],
    })


@parent_bp.get("/payments")
@parent_required
def payments():
    user = g.current_user
    student = _selected_student(user, request.args.get("student_id"))
    summary = compute_fee_summary(student)
    paying = [p for p in get_student_payments(student.id) if p.status in PAID_STATUSES]
    return success({
        "student": serialize_student(student),
        "students": _linked_students_payload(_parent(user)),
        "payments": [_parent_payment_dict(p) for p in paying],
        "payments_count": len(paying),
        "total_paid": summary["total_paid"],
        "total_fee": summary["total_fee"],
        "outstanding": summary["outstanding"],
        "online_gateway_enabled": False,
        "note": summary["note"],
    })


@parent_bp.get("/receipts/<int:receipt_id>")
@parent_required
def download_receipt(receipt_id: int):
    from backend.database.models import FeeReceipt

    user = g.current_user
    parent = _parent(user)
    payment = (
        db.session.query(FeePayment)
        .join(FeeReceipt, FeeReceipt.payment_id == FeePayment.id)
        .filter(FeeReceipt.id == receipt_id)
        .first()
    )
    if payment is None or payment.receipt is None:
        raise ApiError(404, "Receipt not found.", "RECEIPT_NOT_FOUND")
    # Ownership: receipt must belong to a linked child. Otherwise 404 (no existence disclosure).
    try:
        resolve_parent_student(parent, payment.student_id)
    except ApiError:
        raise ApiError(404, "Receipt not found.", "RECEIPT_NOT_FOUND")
    data, filename = get_or_create_receipt_file(payment)
    try:
        db.session.commit()
    except Exception:  # noqa: BLE001
        db.session.rollback()
    return send_file(io.BytesIO(data), mimetype="application/pdf", as_attachment=True,
                     download_name=filename, max_age=0)


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
@parent_bp.get("/notifications")
@parent_required
def notifications():
    return success(notification_service.notifications_payload(g.current_user.id))


@parent_bp.post("/notifications/<int:notification_id>/read")
@parent_required
def mark_notification_read(notification_id: int):
    user = g.current_user
    item = notification_service.mark_read(user.id, notification_id)
    return success({"notification": item, "unread_count": notification_service.unread_count(user.id)},
                   "Notification marked as read.")


@parent_bp.post("/notifications/read-all")
@parent_required
def mark_all_notifications_read():
    user = g.current_user
    updated = notification_service.mark_all_read(user.id)
    return success({"updated": updated, "unread_count": 0}, "All notifications marked as read.")


# ---------------------------------------------------------------------------
# Chat (multi-child aware; only linked children)
# ---------------------------------------------------------------------------
@parent_bp.post("/chat")
@parent_required
def chat_send():
    return success(chat_controller.send_message(g.current_user, get_json_body()))


@parent_bp.get("/chat/sessions")
@parent_required
def chat_sessions():
    return success(chat_controller.list_sessions(g.current_user, request.args.get("student_id")))


@parent_bp.post("/chat/sessions")
@parent_required
def chat_create_session():
    body = request.get_json(silent=True) or {}
    return success(chat_controller.create_session(g.current_user, request.args.get("student_id"), body.get("title")), status=201)


@parent_bp.get("/chat/sessions/<int:session_id>")
@parent_required
def chat_get_session(session_id: int):
    return success(chat_controller.get_session(g.current_user, session_id, request.args.get("student_id")))


@parent_bp.delete("/chat/sessions/<int:session_id>")
@parent_required
def chat_delete_session(session_id: int):
    chat_controller.delete_session(g.current_user, session_id)
    return success(None, "Chat session deleted.")


@parent_bp.get("/chat/history")
@parent_required
def chat_history():
    return success(chat_controller.history(g.current_user, request.args.get("student_id")))


@parent_bp.get("/chat/suggestions")
@parent_required
def chat_suggestions():
    return success(chat_controller.suggestions(g.current_user, request.args.get("student_id"),
                                               language=request.args.get("language")))


__all__ = ["parent_bp"]
