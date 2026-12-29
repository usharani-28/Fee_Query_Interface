"""Fee structures, payments, receipts, pending dues and fee summaries."""
from __future__ import annotations

import secrets
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from backend.database.db_connection import db
from backend.database.models import (
    FeeCategory, FeeDetail, FeePayment, FeeReceipt, FeeStructure, StudentProfile,
)
from backend.services.serializers import iso, money
from backend.utils.errors import ApiError

PAID_STATUSES = ("verified", "recorded")
PAYMENT_METHODS = {
    "offline_record": "Fee office record (offline)",
    "cash": "Cash (recorded at fee office)",
    "upi": "UPI (recorded at fee office)",
    "card": "Card (recorded at fee office)",
    "net_banking": "Net banking (recorded at fee office)",
    "demand_draft": "Demand draft",
    "cheque": "Cheque",
    "dd": "Demand draft",
}
PAYMENT_METHOD_ALIASES = {
    "offline": "offline_record", "fee office": "offline_record", "fee_office": "offline_record",
    "offline_record": "offline_record", "cash": "cash", "upi": "upi", "gpay": "upi", "phonepe": "upi",
    "card": "card", "debit card": "card", "credit card": "card", "net banking": "net_banking",
    "netbanking": "net_banking", "net_banking": "net_banking", "demand draft": "demand_draft",
    "dd": "demand_draft", "demand_draft": "demand_draft", "cheque": "cheque", "check": "cheque",
}

NON_PAYABLE_STATUSES = ("pending", "failed")


def _today() -> date:
    return datetime.now(timezone.utc).date()


def normalize_payment_method(value: Any) -> str:
    raw = str(value or "offline_record").strip().lower()
    return PAYMENT_METHOD_ALIASES.get(raw, raw if raw in PAYMENT_METHODS else None) or "offline_record"


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------
def category_to_dict(category: FeeCategory) -> dict[str, Any]:
    return {
        "id": category.id, "name": category.name, "code": category.code,
        "description": category.description,
    }


def payment_to_dict(payment: FeePayment, *, include_student: bool = False) -> dict[str, Any]:
    receipt = payment.receipt
    data = {
        "id": payment.id,
        "student_id": payment.student_id,
        "fee_structure_id": payment.fee_structure_id,
        "category_id": payment.fee_category_id,
        "category_name": payment.category.name if payment.category else "General / unallocated",
        "category_code": payment.category.code if payment.category else None,
        "amount": money(payment.amount),
        "payment_date": iso(payment.payment_date),
        "payment_method": payment.payment_method,
        "payment_method_label": PAYMENT_METHODS.get(payment.payment_method, payment.payment_method.replace("_", " ").title()),
        "reference_number": payment.reference_number,
        "status": payment.status,
        "status_label": "Verified (fee-office record)" if payment.status == "verified" else payment.status.replace("_", " ").title(),
        "remarks": payment.remarks,
        "recorded_at": iso(payment.created_at),
        "is_online_gateway_transaction": False,
        "record_note": "Admin-verified fee-office payment record. No live online payment gateway is integrated.",
        "receipt": {
            "id": receipt.id, "receipt_number": receipt.receipt_number, "issued_at": iso(receipt.issued_at),
            "download_url": f"/api/student/receipts/{receipt.id}",
        } if receipt else None,
    }
    if include_student and payment.student is not None:
        student = payment.student
        data["student_name"] = student.user.full_name if student.user else ""
        data["student_roll_number"] = student.roll_number
        data["student_department"] = student.department
    return data


def structure_to_dict(structure: FeeStructure, paid_by_category: dict[int, Decimal] | None = None) -> dict[str, Any]:
    paid_by_category = paid_by_category or {}
    details = []
    paid_total = Decimal("0")
    for detail in structure.details:
        amount = Decimal(detail.amount)
        paid = min(Decimal(paid_by_category.get(detail.fee_category_id, Decimal("0"))), amount)
        paid_total += paid
        outstanding = max(amount - paid, Decimal("0"))
        details.append({
            "id": detail.id,
            "category_id": detail.fee_category_id,
            "category_name": detail.category.name if detail.category else "",
            "category_code": detail.category.code if detail.category else "",
            "amount": money(amount),
            "paid": money(paid),
            "outstanding": money(outstanding),
            "due_date": iso(detail.due_date),
            "description": detail.description,
            "is_overdue": bool(outstanding > 0 and detail.due_date and detail.due_date < _today()),
        })
    total = Decimal(structure.total_amount or 0)
    return {
        "id": structure.id,
        "student_id": structure.student_id,
        "title": structure.title,
        "academic_year": structure.academic_year,
        "year_of_study": structure.year_of_study,
        "semester": structure.semester,
        "total_amount": money(total),
        "paid_amount": money(min(paid_total, total)),
        "outstanding_amount": money(max(total - paid_total, Decimal("0"))),
        "notes": structure.notes,
        "details": details,
        "created_at": iso(structure.created_at),
        "updated_at": iso(structure.updated_at),
    }


# ---------------------------------------------------------------------------
# Fee summary
# ---------------------------------------------------------------------------
def _paid_by_category(student_id: int) -> dict[int, Decimal]:
    rows = (
        db.session.query(FeePayment.fee_category_id, func.coalesce(func.sum(FeePayment.amount), 0))
        .filter(FeePayment.student_id == student_id, FeePayment.status.in_(PAID_STATUSES))
        .group_by(FeePayment.fee_category_id)
        .all()
    )
    return {int(cat_id): Decimal(amount) for cat_id, amount in rows if cat_id is not None}


def compute_fee_summary(student: StudentProfile) -> dict[str, Any]:
    """Aggregate a student's fee structure, verified payments and outstanding dues."""
    structures = (
        db.session.query(FeeStructure)
        .filter(FeeStructure.student_id == student.id)
        .order_by(FeeStructure.academic_year.desc(), FeeStructure.year_of_study, FeeStructure.semester, FeeStructure.id)
        .all()
    )
    paid_map = _paid_by_category(student.id)
    payments = (
        db.session.query(FeePayment)
        .filter(FeePayment.student_id == student.id, FeePayment.status.in_(PAID_STATUSES))
        .order_by(FeePayment.payment_date.desc(), FeePayment.id.desc())
        .all()
    )
    total_paid = sum((Decimal(p.amount) for p in payments), Decimal("0"))
    today = _today()

    category_totals: dict[int, dict[str, Any]] = {}
    total_fee = Decimal("0")
    for structure in structures:
        for detail in structure.details:
            amount = Decimal(detail.amount)
            total_fee += amount
            entry = category_totals.setdefault(detail.fee_category_id, {
                "category_id": detail.fee_category_id,
                "category_name": detail.category.name if detail.category else "Fee",
                "category_code": detail.category.code if detail.category else "fee",
                "amount": Decimal("0"),
                "due_dates": [],
            })
            entry["amount"] += amount
            if detail.due_date:
                entry["due_dates"].append(detail.due_date)

    categories: list[dict[str, Any]] = []
    deadlines: list[dict[str, Any]] = []
    for cat_id, entry in category_totals.items():
        amount = entry["amount"]
        paid = paid_map.get(cat_id, Decimal("0"))
        allocated_paid = min(paid, amount)
        outstanding = max(amount - allocated_paid, Decimal("0"))
        due_date = min(entry["due_dates"]) if entry["due_dates"] else None
        if outstanding <= 0:
            status = "paid"
        elif allocated_paid > 0:
            status = "partial"
        else:
            status = "unpaid"
        overdue = bool(outstanding > 0 and due_date and due_date < today)
        cat = {
            "category_id": cat_id,
            "category_name": entry["category_name"],
            "category_code": entry["category_code"],
            "amount": money(amount),
            "paid": money(allocated_paid),
            "outstanding": money(outstanding),
            "paid_raw": money(paid),
            "due_date": iso(due_date),
            "status": status,
            "overdue": overdue,
        }
        categories.append(cat)
        if outstanding > 0 and due_date:
            deadlines.append({
                "category": entry["category_name"], "category_code": entry["category_code"],
                "outstanding": money(outstanding), "due_date": iso(due_date), "overdue": overdue,
            })
    categories.sort(key=lambda c: (c["due_date"] or "9999-12-31", c["category_name"]))
    deadlines.sort(key=lambda d: d["due_date"] or "9999-12-31")

    outstanding_total = max(total_fee - total_paid, Decimal("0"))
    if not structures:
        status = "no_fee_structure"
        is_overdue = False
    elif outstanding_total <= 0:
        status = "paid"
        is_overdue = False
    else:
        is_overdue = any(d["overdue"] for d in deadlines)
        status = "overdue" if is_overdue else ("partial" if total_paid > 0 else "unpaid")

    upcoming = [d for d in deadlines if d["due_date"] and d["due_date"] >= iso(today)]
    overdue_deadlines = [d for d in deadlines if d["overdue"]]
    next_due = upcoming[0] if upcoming else (overdue_deadlines[-1] if overdue_deadlines else None)

    return {
        "student": {
            "id": student.id, "full_name": student.user.full_name if student.user else "",
            "roll_number": student.roll_number, "department": student.department,
            "academic_year": student.academic_year, "year_of_study": student.year_of_study,
            "semester": student.semester,
        },
        "generated_on": iso(today),
        "has_fee_structure": bool(structures),
        "total_fee": money(total_fee),
        "total_paid": money(total_paid),
        "outstanding": money(outstanding_total),
        "status": status,
        "is_overdue": is_overdue,
        "has_any_payment": bool(payments),
        "next_due_date": next_due,
        "categories": categories,
        "deadlines": deadlines,
        "upcoming_deadlines": upcoming,
        "overdue_deadlines": overdue_deadlines,
        "structures": [structure_to_dict(s, paid_map) for s in structures],
        "payments_count": len(payments),
        "last_payment_date": iso(payments[0].payment_date) if payments else None,
        "note": "Payments are admin-verified fee-office records; no online payment gateway is integrated.",
    }


def get_student_payments(student_id: int) -> list[FeePayment]:
    return (
        db.session.query(FeePayment)
        .filter(FeePayment.student_id == student_id)
        .order_by(FeePayment.payment_date.desc(), FeePayment.id.desc())
        .all()
    )


def get_student_fee_structures(student_id: int) -> list[FeeStructure]:
    return (
        db.session.query(FeeStructure)
        .filter(FeeStructure.student_id == student_id)
        .order_by(FeeStructure.academic_year.desc(), FeeStructure.year_of_study, FeeStructure.semester, FeeStructure.id)
        .all()
    )


# ---------------------------------------------------------------------------
# Categories (admin)
# ---------------------------------------------------------------------------
def list_categories() -> list[FeeCategory]:
    return db.session.query(FeeCategory).order_by(FeeCategory.id).all()


def create_category(data: dict[str, Any]) -> FeeCategory:
    from backend.utils.validators import clean_string

    name = clean_string(data.get("name"), "name", max_len=100)
    code = clean_string(data.get("code"), "code", max_len=30).lower().replace(" ", "_")
    description = clean_string(data.get("description"), "description", max_len=500, required=False) or None
    if db.session.query(FeeCategory).filter(func.lower(FeeCategory.name) == name.lower()).first():
        raise ApiError(409, f"A fee category named '{name}' already exists.", "CATEGORY_EXISTS")
    if db.session.query(FeeCategory).filter(FeeCategory.code == code).first():
        raise ApiError(409, f"A fee category with code '{code}' already exists.", "CATEGORY_CODE_EXISTS")
    category = FeeCategory(name=name, code=code, description=description)
    db.session.add(category)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "Fee category already exists.", "CATEGORY_EXISTS")
    return category


def update_category(category_id: int, data: dict[str, Any]) -> FeeCategory:
    from backend.utils.validators import clean_string

    category = db.session.get(FeeCategory, category_id)
    if not category:
        raise ApiError(404, "Fee category not found.", "CATEGORY_NOT_FOUND")
    if "name" in data:
        name = clean_string(data.get("name"), "name", max_len=100)
        clash = db.session.query(FeeCategory).filter(func.lower(FeeCategory.name) == name.lower(), FeeCategory.id != category.id).first()
        if clash:
            raise ApiError(409, "Another fee category already uses this name.", "CATEGORY_EXISTS")
        category.name = name
    if "description" in data:
        category.description = clean_string(data.get("description"), "description", max_len=500, required=False) or None
    db.session.commit()
    return category


def delete_category(category_id: int) -> None:
    category = db.session.get(FeeCategory, category_id)
    if not category:
        raise ApiError(404, "Fee category not found.", "CATEGORY_NOT_FOUND")
    in_use = db.session.query(FeeDetail.id).filter(FeeDetail.fee_category_id == category_id).first()
    in_payments = db.session.query(FeePayment.id).filter(FeePayment.fee_category_id == category_id).first()
    if in_use or in_payments:
        raise ApiError(409, "This fee category is used by fee structures or payments and cannot be deleted.", "CATEGORY_IN_USE")
    db.session.delete(category)
    db.session.commit()


# ---------------------------------------------------------------------------
# Fee structures (admin)
# ---------------------------------------------------------------------------
def list_fee_structures(student_id: int | None = None, academic_year: str | None = None) -> list[dict[str, Any]]:
    query = db.session.query(FeeStructure)
    if student_id:
        query = query.filter(FeeStructure.student_id == student_id)
    if academic_year:
        query = query.filter(FeeStructure.academic_year == academic_year)
    structures = query.order_by(FeeStructure.student_id, FeeStructure.academic_year.desc(), FeeStructure.id.desc()).all()
    paid_cache: dict[int, dict[int, Decimal]] = {}
    result = []
    for structure in structures:
        if structure.student_id not in paid_cache:
            paid_cache[structure.student_id] = _paid_by_category(structure.student_id)
        data = structure_to_dict(structure, paid_cache[structure.student_id])
        student = structure.student
        data["student_name"] = student.user.full_name if student and student.user else ""
        data["student_roll_number"] = student.roll_number if student else ""
        data["student_department"] = student.department if student else ""
        result.append(data)
    return result


def _parse_details(raw_details: Any) -> list[dict[str, Any]]:
    from backend.utils.validators import validate_date, validate_decimal, validate_int

    if not isinstance(raw_details, list) or not raw_details:
        raise ApiError(422, "At least one fee detail (category + amount) is required.", "VALIDATION_ERROR", {"details": "required"})
    parsed: list[dict[str, Any]] = []
    seen_categories: set[int] = set()
    for i, item in enumerate(raw_details):
        if not isinstance(item, dict):
            raise ApiError(422, f"details[{i}] must be an object.", "VALIDATION_ERROR")
        category_id = validate_int(item.get("fee_category_id") or item.get("category_id"), f"details[{i}].fee_category_id", minimum=1)
        category = db.session.get(FeeCategory, category_id)
        if not category:
            raise ApiError(422, f"Fee category {category_id} does not exist.", "CATEGORY_NOT_FOUND")
        if category_id in seen_categories:
            raise ApiError(422, f"Fee category '{category.name}' is listed more than once.", "DUPLICATE_CATEGORY")
        seen_categories.add(category_id)
        amount = validate_decimal(item.get("amount"), f"details[{i}].amount", minimum=Decimal("1"), maximum=Decimal("10000000"))
        due_date = validate_date(item.get("due_date"), f"details[{i}].due_date", required=False)
        description = (str(item.get("description") or "").strip()[:255]) or None
        parsed.append({"fee_category_id": category_id, "amount": amount, "due_date": due_date, "description": description})
    return parsed


def create_fee_structure(admin_user, data: dict[str, Any]) -> dict[str, Any]:
    from backend.utils.validators import clean_string, validate_academic_year, validate_int, validate_semester, validate_year_of_study

    student_id = validate_int(data.get("student_id"), "student_id", minimum=1)
    student = db.session.get(StudentProfile, student_id)
    if not student:
        raise ApiError(404, "Student not found.", "STUDENT_NOT_FOUND")
    academic_year = validate_academic_year(data.get("academic_year") or student.academic_year)
    year_of_study = validate_year_of_study(data.get("year_of_study") or student.year_of_study)
    semester = validate_semester(data.get("semester") or student.semester)
    title = clean_string(data.get("title") or f"Fee structure {academic_year}", "title", max_len=150)
    notes = clean_string(data.get("notes"), "notes", max_len=1000, required=False) or None
    if db.session.query(FeeStructure).filter_by(student_id=student_id, academic_year=academic_year, year_of_study=year_of_study, semester=semester).first():
        raise ApiError(409, "A fee structure already exists for this student, academic year and term.", "FEE_STRUCTURE_EXISTS")
    details = _parse_details(data.get("details"))
    total = sum((d["amount"] for d in details), Decimal("0"))
    structure = FeeStructure(
        student_id=student_id, academic_year=academic_year, year_of_study=year_of_study, semester=semester,
        title=title, notes=notes, total_amount=total, created_by=admin_user.id if admin_user else None,
    )
    db.session.add(structure)
    db.session.flush()
    for d in details:
        db.session.add(FeeDetail(fee_structure_id=structure.id, **d))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "Fee structure conflicts with existing data.", "FEE_STRUCTURE_CONFLICT")
    db.session.refresh(structure)
    return structure_to_dict(structure, _paid_by_category(student_id))


def update_fee_structure(structure_id: int, data: dict[str, Any]) -> dict[str, Any]:
    from backend.utils.validators import clean_string

    structure = db.session.get(FeeStructure, structure_id)
    if not structure:
        raise ApiError(404, "Fee structure not found.", "FEE_STRUCTURE_NOT_FOUND")
    if "title" in data:
        structure.title = clean_string(data.get("title"), "title", max_len=150)
    if "notes" in data:
        structure.notes = clean_string(data.get("notes"), "notes", max_len=1000, required=False) or None
    if "details" in data:
        details = _parse_details(data.get("details"))
        for old in list(structure.details):
            db.session.delete(old)
        db.session.flush()
        for d in details:
            db.session.add(FeeDetail(fee_structure_id=structure.id, **d))
        structure.total_amount = sum((d["amount"] for d in details), Decimal("0"))
    structure.updated_at = datetime.now(timezone.utc)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "Fee structure update conflicts with existing data.", "FEE_STRUCTURE_CONFLICT")
    db.session.refresh(structure)
    return structure_to_dict(structure, _paid_by_category(structure.student_id))


def delete_fee_structure(structure_id: int) -> None:
    structure = db.session.get(FeeStructure, structure_id)
    if not structure:
        raise ApiError(404, "Fee structure not found.", "FEE_STRUCTURE_NOT_FOUND")
    linked_payment = db.session.query(FeePayment.id).filter(FeePayment.fee_structure_id == structure_id).first()
    if linked_payment:
        raise ApiError(409, "Recorded payments reference this fee structure. Delete those payments first.", "FEE_STRUCTURE_HAS_PAYMENTS")
    db.session.delete(structure)
    db.session.commit()


# ---------------------------------------------------------------------------
# Payments & receipts (admin)
# ---------------------------------------------------------------------------
def record_payment(admin_user, data: dict[str, Any]) -> dict[str, Any]:
    from backend.utils.validators import clean_string, validate_date, validate_decimal, validate_int

    student_id = validate_int(data.get("student_id"), "student_id", minimum=1)
    student = db.session.get(StudentProfile, student_id)
    if not student:
        raise ApiError(404, "Student not found.", "STUDENT_NOT_FOUND")
    category_id = data.get("fee_category_id") or data.get("category_id")
    category = None
    if category_id not in (None, ""):
        category = db.session.get(FeeCategory, validate_int(category_id, "fee_category_id", minimum=1))
        if not category:
            raise ApiError(422, "Selected fee category does not exist.", "CATEGORY_NOT_FOUND")
    structure_id = data.get("fee_structure_id")
    structure = None
    if structure_id not in (None, ""):
        structure = db.session.get(FeeStructure, validate_int(structure_id, "fee_structure_id", minimum=1))
        if not structure or structure.student_id != student.id:
            raise ApiError(422, "Fee structure does not belong to the selected student.", "FEE_STRUCTURE_MISMATCH")
    amount = validate_decimal(data.get("amount"), "amount", minimum=Decimal("1"), maximum=Decimal("10000000"))
    payment_date = validate_date(data.get("payment_date") or _today().isoformat(), "payment_date")
    if payment_date > _today():
        raise ApiError(422, "Payment date cannot be in the future.", "VALIDATION_ERROR", {"payment_date": "future"})
    method_raw = str(data.get("payment_method") or "offline_record").strip().lower()
    payment_method = PAYMENT_METHOD_ALIASES.get(method_raw, method_raw)
    if payment_method not in PAYMENT_METHODS:
        raise ApiError(422, "Unsupported payment method. Use one of: " + ", ".join(sorted(PAYMENT_METHODS)), "VALIDATION_ERROR", {"payment_method": "invalid"})
    reference = clean_string(data.get("reference_number"), "reference_number", max_len=80, required=False) or None
    remarks = clean_string(data.get("remarks"), "remarks", max_len=255, required=False) or None
    if reference and db.session.query(FeePayment.id).filter(FeePayment.reference_number == reference).first():
        raise ApiError(409, "A payment with this reference number already exists.", "DUPLICATE_REFERENCE")
    if not reference:
        for _ in range(5):
            candidate = f"FQA-{payment_date.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"
            if not db.session.query(FeePayment.id).filter(FeePayment.reference_number == candidate).first():
                reference = candidate
                break
    status = "verified"  # admin-recorded payments are verified offline fee-office records
    payment = FeePayment(
        student_id=student.id, fee_structure_id=structure.id if structure else None,
        fee_category_id=category.id if category else None, amount=amount, payment_date=payment_date,
        payment_method=payment_method, reference_number=reference, status=status, remarks=remarks,
        recorded_by=admin_user.id if admin_user else None,
    )
    db.session.add(payment)
    db.session.flush()
    receipt = FeeReceipt(payment_id=payment.id, receipt_number=f"RCPT-{payment_date.year}-{payment.id:06d}")
    db.session.add(receipt)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(409, "Payment could not be recorded (duplicate reference number).", "PAYMENT_CONFLICT")
    db.session.refresh(payment)
    return {"payment": payment_to_dict(payment, include_student=True), "receipt": payment_to_dict(payment)["receipt"]}


def delete_payment(payment_id: int) -> None:
    payment = db.session.get(FeePayment, payment_id)
    if not payment:
        raise ApiError(404, "Payment not found.", "PAYMENT_NOT_FOUND")
    db.session.delete(payment)
    db.session.commit()


def list_all_payments(student_id: int | None = None, limit: int = 200) -> list[dict[str, Any]]:
    query = db.session.query(FeePayment)
    if student_id:
        query = query.filter(FeePayment.student_id == student_id)
    payments = query.order_by(FeePayment.payment_date.desc(), FeePayment.id.desc()).limit(max(1, min(limit, 1000))).all()
    return [payment_to_dict(p, include_student=True) for p in payments]


def list_pending_dues() -> list[dict[str, Any]]:
    students = db.session.query(StudentProfile).order_by(StudentProfile.roll_number).all()
    dues: list[dict[str, Any]] = []
    for student in students:
        summary = compute_fee_summary(student)
        if summary["outstanding"] > 0:
            dues.append({
                "student_id": student.id, "full_name": student.user.full_name if student.user else "",
                "roll_number": student.roll_number, "department": student.department,
                "academic_year": student.academic_year, "semester": student.semester,
                "total_fee": summary["total_fee"], "total_paid": summary["total_paid"],
                "outstanding": summary["outstanding"], "status": summary["status"],
                "next_due_date": summary["next_due_date"],
            })
    dues.sort(key=lambda d: d["outstanding"], reverse=True)
    return dues
