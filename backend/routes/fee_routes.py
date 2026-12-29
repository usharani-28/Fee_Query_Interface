"""Fee management endpoints (admin CRUD) + authenticated category listing + receipts."""
from __future__ import annotations

import io

from flask import Blueprint, g, request, send_file

from backend.database.db_connection import db
from backend.database.models import FeePayment
from backend.services import fee_service
from backend.services.receipt_service import get_or_create_receipt_file
from backend.utils.auth import admin_required, token_required
from backend.utils.errors import ApiError, success
from backend.utils.validators import get_json_body, validate_int

fee_bp = Blueprint("fees", __name__)


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------
@fee_bp.route("/api/fees/categories", methods=["GET"])
@token_required()
def categories_any_role():
    """Authenticated users may read category names/codes (needed for localized labels)."""
    return success({"categories": [fee_service.category_to_dict(c) for c in fee_service.list_categories()]})


@fee_bp.route("/api/admin/fees/categories", methods=["GET"])
@admin_required
def admin_categories_list():
    return success({"categories": [fee_service.category_to_dict(c) for c in fee_service.list_categories()]})


@fee_bp.route("/api/admin/fees/categories", methods=["POST"])
@admin_required
def admin_categories_create():
    category = fee_service.create_category(get_json_body())
    return success({"category": fee_service.category_to_dict(category)}, "Fee category created.", 201)


@fee_bp.route("/api/admin/fees/categories/<int:category_id>", methods=["PUT"])
@admin_required
def admin_categories_update(category_id: int):
    category = fee_service.update_category(category_id, get_json_body())
    return success({"category": fee_service.category_to_dict(category)}, "Fee category updated.")


@fee_bp.route("/api/admin/fees/categories/<int:category_id>", methods=["DELETE"])
@admin_required
def admin_categories_delete(category_id: int):
    fee_service.delete_category(category_id)
    return success(None, "Fee category deleted.")


# ---------------------------------------------------------------------------
# Fee structures  (/api/fees[...] are spec-named aliases; admin only)
# ---------------------------------------------------------------------------
@fee_bp.route("/api/admin/fees/structures", methods=["GET"])
@fee_bp.route("/api/fees", methods=["GET"])
@admin_required
def admin_structures_list():
    student_id = request.args.get("student_id")
    academic_year = (request.args.get("academic_year") or "").strip() or None
    sid = validate_int(student_id, "student_id", minimum=1) if student_id not in (None, "") else None
    structures = fee_service.list_fee_structures(student_id=sid, academic_year=academic_year)
    return success({"structures": structures, "count": len(structures)})


@fee_bp.route("/api/admin/fees/structures", methods=["POST"])
@fee_bp.route("/api/fees", methods=["POST"])
@admin_required
def admin_structures_create():
    structure = fee_service.create_fee_structure(g.current_user, get_json_body())
    return success({"structure": structure}, "Fee structure created.", 201)


@fee_bp.route("/api/admin/fees/structures/<int:structure_id>", methods=["PUT"])
@fee_bp.route("/api/fees/<int:structure_id>", methods=["PUT"])
@admin_required
def admin_structures_update(structure_id: int):
    structure = fee_service.update_fee_structure(structure_id, get_json_body())
    return success({"structure": structure}, "Fee structure updated.")


@fee_bp.route("/api/admin/fees/structures/<int:structure_id>", methods=["DELETE"])
@fee_bp.route("/api/fees/<int:structure_id>", methods=["DELETE"])
@admin_required
def admin_structures_delete(structure_id: int):
    fee_service.delete_fee_structure(structure_id)
    return success(None, "Fee structure deleted.")


# ---------------------------------------------------------------------------
# Payments & receipts (admin-verified offline fee-office records only)
# ---------------------------------------------------------------------------
@fee_bp.route("/api/admin/fees/payments", methods=["GET"])
@admin_required
def admin_payments_list():
    student_id = request.args.get("student_id")
    sid = validate_int(student_id, "student_id", minimum=1) if student_id not in (None, "") else None
    limit = validate_int(request.args.get("limit") or 200, "limit", minimum=1, maximum=1000)
    payments = fee_service.list_all_payments(student_id=sid, limit=limit)
    return success({"payments": payments, "count": len(payments), "online_gateway_enabled": False})


@fee_bp.route("/api/admin/fees/payments", methods=["POST"])
@admin_required
def admin_payments_create():
    result = fee_service.record_payment(g.current_user, get_json_body())
    return success(result, "Payment recorded as an admin-verified fee-office record.", 201)


@fee_bp.route("/api/admin/fees/payments/<int:payment_id>", methods=["DELETE"])
@admin_required
def admin_payments_delete(payment_id: int):
    fee_service.delete_payment(payment_id)
    return success(None, "Payment record deleted.")


@fee_bp.route("/api/admin/fees/pending", methods=["GET"])
@admin_required
def admin_pending_dues():
    dues = fee_service.list_pending_dues()
    return success({"pending_dues": dues, "count": len(dues)})


@fee_bp.route("/api/admin/receipts/<int:payment_id>", methods=["GET"])
@admin_required
def admin_receipt(payment_id: int):
    payment = db.session.get(FeePayment, payment_id)
    if payment is None or payment.receipt is None:
        raise ApiError(404, "Payment receipt not found.", "RECEIPT_NOT_FOUND")
    data, filename = get_or_create_receipt_file(payment)
    try:
        db.session.commit()
    except Exception:  # noqa: BLE001
        db.session.rollback()
    return send_file(io.BytesIO(data), mimetype="application/pdf", as_attachment=True,
                     download_name=filename, max_age=0)


__all__ = ["fee_bp"]
