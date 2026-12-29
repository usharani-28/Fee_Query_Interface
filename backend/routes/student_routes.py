"""Student endpoints: /api/student/* (own authorized records only)."""
from __future__ import annotations

import io

from flask import Blueprint, g, request, send_file

from backend.controllers import chat_controller
from backend.database.db_connection import db
from backend.database.models import FeePayment, FeeReceipt
from backend.services import auth_service, notification_service
from backend.services.access_control import get_student_profile
from backend.services.fee_service import (
    PAID_STATUSES, category_to_dict, compute_fee_summary, get_student_payments, list_categories,
    payment_to_dict,
)
from backend.services.receipt_service import get_or_create_receipt_file
from backend.services.response_service import suggested_questions
from backend.services.serializers import serialize_student, serialize_user
from backend.utils.auth import student_required
from backend.utils.errors import ApiError, success
from backend.utils.validators import get_json_body

student_bp = Blueprint("student", __name__, url_prefix="/api/student")


def _student(user):
    return get_student_profile(user)


def _paid_payments(student_id: int) -> list[FeePayment]:
    return [p for p in get_student_payments(student_id) if p.status in PAID_STATUSES]


# ---------------------------------------------------------------------------
# Dashboard / profile
# ---------------------------------------------------------------------------
@student_bp.get("/dashboard")
@student_required
def dashboard():
    user = g.current_user
    student = _student(user)
    summary = compute_fee_summary(student)
    payments = _paid_payments(student.id)
    return success({
        "student": serialize_student(student),
        "account": serialize_user(user),
        "summary": summary,
        "recent_payments": [payment_to_dict(p) for p in payments[:4]],
        "payments_count": summary["payments_count"],
        "notifications": notification_service.list_notifications(user.id, limit=5),
        "unread_count": notification_service.unread_count(user.id),
        "suggested_questions": suggested_questions("en"),
        "note": summary["note"],
    })


@student_bp.get("/profile")
@student_required
def get_profile():
    user = g.current_user
    student = _student(user)
    return success({
        "account": serialize_user(user),
        "profile": serialize_student(student),
        "login_id": user.email,
        "note": "Roll number, department and academic details are administrator-managed. Contact the fee office for corrections.",
    })


@student_bp.put("/profile")
@student_required
def update_profile():
    user = g.current_user
    payload = auth_service.update_profile(user, get_json_body())
    return success({"user": payload}, "Profile updated successfully.")


# ---------------------------------------------------------------------------
# Fees / payments / receipts
# ---------------------------------------------------------------------------
@student_bp.get("/fees")
@student_required
def fees():
    user = g.current_user
    student = _student(user)
    summary = compute_fee_summary(student)
    return success({
        "student": serialize_student(student),
        "summary": summary,
        "fee_structures": summary["structures"],
        "categories": [category_to_dict(c) for c in list_categories()],
        "note": summary["note"],
    })


@student_bp.get("/payments")
@student_required
def payments():
    user = g.current_user
    student = _student(user)
    summary = compute_fee_summary(student)
    rows = _paid_payments(student.id)
    return success({
        "student": serialize_student(student),
        "payments": [payment_to_dict(p) for p in rows],
        "payments_count": len(rows),
        "total_paid": summary["total_paid"],
        "total_fee": summary["total_fee"],
        "outstanding": summary["outstanding"],
        "online_gateway_enabled": False,
        "note": summary["note"],
    })


@student_bp.get("/receipts/<int:receipt_id>")
@student_required
def download_receipt(receipt_id: int):
    user = g.current_user
    student = _student(user)
    payment = (
        db.session.query(FeePayment)
        .join(FeeReceipt, FeeReceipt.payment_id == FeePayment.id)
        .filter(FeeReceipt.id == receipt_id, FeePayment.student_id == student.id)
        .first()
    )
    if payment is None or payment.receipt is None:
        raise ApiError(404, "Receipt not found.", "RECEIPT_NOT_FOUND")
    return _send_receipt(payment)


@student_bp.get("/payments/<int:payment_id>/receipt")
@student_required
def download_payment_receipt(payment_id: int):
    user = g.current_user
    student = _student(user)
    payment = db.session.get(FeePayment, payment_id)
    if payment is None or payment.student_id != student.id or payment.receipt is None:
        raise ApiError(404, "Receipt not found.", "RECEIPT_NOT_FOUND")
    return _send_receipt(payment)


def _send_receipt(payment: FeePayment):
    data, filename = get_or_create_receipt_file(payment)
    try:
        db.session.commit()  # persist generated receipt.file_path
    except Exception:  # noqa: BLE001
        db.session.rollback()
    return send_file(
        io.BytesIO(data), mimetype="application/pdf", as_attachment=True, download_name=filename,
        max_age=0,
    )


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
@student_bp.get("/notifications")
@student_required
def notifications():
    return success(notification_service.notifications_payload(g.current_user.id))


@student_bp.post("/notifications/<int:notification_id>/read")
@student_required
def mark_notification_read(notification_id: int):
    user = g.current_user
    item = notification_service.mark_read(user.id, notification_id)
    return success({"notification": item, "unread_count": notification_service.unread_count(user.id)},
                   "Notification marked as read.")


@student_bp.post("/notifications/read-all")
@student_required
def mark_all_notifications_read():
    user = g.current_user
    updated = notification_service.mark_all_read(user.id)
    return success({"updated": updated, "unread_count": 0}, "All notifications marked as read.")


# ---------------------------------------------------------------------------
# Chat (aliases to shared controller, student scope fixed to own profile)
# ---------------------------------------------------------------------------
@student_bp.post("/chat")
@student_required
def chat_send():
    return success(chat_controller.send_message(g.current_user, get_json_body()))


@student_bp.get("/chat/sessions")
@student_required
def chat_sessions():
    return success(chat_controller.list_sessions(g.current_user, request.args.get("student_id")))


@student_bp.post("/chat/sessions")
@student_required
def chat_create_session():
    body = request.get_json(silent=True) or {}
    return success(chat_controller.create_session(g.current_user, request.args.get("student_id"), body.get("title")), status=201)


@student_bp.get("/chat/sessions/<int:session_id>")
@student_required
def chat_get_session(session_id: int):
    return success(chat_controller.get_session(g.current_user, session_id))


@student_bp.delete("/chat/sessions/<int:session_id>")
@student_required
def chat_delete_session(session_id: int):
    chat_controller.delete_session(g.current_user, session_id)
    return success(None, "Chat session deleted.")


@student_bp.get("/chat/history")
@student_required
def chat_history():
    return success(chat_controller.history(g.current_user))


@student_bp.get("/chat/suggestions")
@student_required
def chat_suggestions():
    return success(chat_controller.suggestions(g.current_user, language=request.args.get("language")))


__all__ = ["student_bp"]
