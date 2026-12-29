"""Fee receipt PDF generation (PyMuPDF) for admin-verified fee records."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

import fitz  # PyMuPDF

from backend.config import Config
from backend.services.fee_service import PAYMENT_METHODS
from backend.services.response_service import format_inr, format_date

RECEIPTS_DIR = Config.PROCESSED_DIR / "receipts"


def _ascii(value: str) -> str:
    return (value or "").encode("ascii", "replace").decode("ascii")


def build_receipt_pdf(payment) -> bytes:
    """Render an A4 fee receipt from a FeePayment row (admin-verified record)."""
    receipt = payment.receipt
    student = payment.student
    user = student.user if student else None
    receipt_number = receipt.receipt_number if receipt else f"RCPT-{payment.id}"
    category_name = payment.category.name if payment.category else "General / Unallocated"
    amount_text = "Rs. " + format_inr(payment.amount).replace("₹", "").strip()
    issued = datetime.now(timezone.utc)
    if receipt and receipt.issued_at:
        issued = receipt.issued_at

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4
    left = 50
    y = 60

    def line(text: str, size: float = 10.5, gap: float = 18, *, bold: bool = False) -> None:
        nonlocal y
        page.insert_text((left, y), _ascii(text), fontsize=size, fontname="hebo" if bold else "helv", color=(0.08, 0.1, 0.15))
        y += gap

    line("COLLEGE FEE OFFICE", 16, 22, bold=True)
    line("DEMONSTRATION FEE RECEIPT - verified fee-office payment record", 9, 26)
    page.draw_line(fitz.Point(left, y - 8), fitz.Point(545, y - 8), color=(0.2, 0.3, 0.6), width=1.5)
    y += 10
    line(f"Receipt No: {receipt_number}", 12, 20, bold=True)
    line(f"Receipt date: {format_date(issued.date().isoformat())}", 10, 16)
    line(f"Payment date: {format_date(payment.payment_date.isoformat())}", 10, 22)

    line("STUDENT DETAILS", 11, 18, bold=True)
    line(f"Name: {user.full_name if user else '-'}", 10, 16)
    line(f"Roll number: {student.roll_number if student else '-'}", 10, 16)
    line(f"Department: {student.department if student else '-'}   |   Academic year: {student.academic_year if student else '-'}", 10, 16)
    line(f"Year / Semester: {student.year_of_study if student else '-'} / {student.semester if student else '-'}", 10, 22)

    line("PAYMENT DETAILS", 11, 18, bold=True)
    line(f"Fee category: {category_name}", 10, 16)
    line(f"Amount received: {amount_text}", 11, 18, bold=True)
    line(f"Payment method: {PAYMENT_METHODS.get(payment.payment_method, payment.payment_method)}", 10, 16)
    line(f"Reference number: {payment.reference_number}", 10, 16)
    line(f"Record status: {payment.status} (admin-verified fee-office record)", 10, 16)
    if payment.remarks:
        line(f"Remarks: {payment.remarks[:120]}", 10, 16)
    y += 6

    note = (
        "NOTE: This receipt is generated from a fee-office verified payment record stored in the "
        "college fee database. It is not proof of a live online payment gateway transaction. "
        "Demonstration data is fictional and intended for academic project testing only."
    )
    rect = fitz.Rect(left, y, 545, y + 70)
    page.insert_textbox(rect, _ascii(note), fontsize=9, fontname="helv", color=(0.35, 0.38, 0.45), align=0)
    y += 84
    line("This is a computer-generated receipt.", 8.5, 12)

    doc.set_metadata({"title": f"Fee Receipt {receipt_number}", "author": "Education Fee Query Assistant",
                      "subject": "Verified fee-office payment record"})
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def get_or_create_receipt_file(payment) -> tuple[bytes, str]:
    """Return (pdf_bytes, download_filename); stores the PDF under data/processed/receipts."""
    receipt = payment.receipt
    if receipt is None:
        raise ValueError("Payment has no receipt record.")
    RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)
    safe_number = re.sub(r"[^A-Za-z0-9_-]", "_", receipt.receipt_number)
    path = Path(receipt.file_path) if receipt.file_path else RECEIPTS_DIR / f"{safe_number}.pdf"
    if path.exists() and path.stat().st_size > 0:
        data = path.read_bytes()
    else:
        data = build_receipt_pdf(payment)
        path.write_bytes(data)
        receipt.file_path = str(path)
    return data, f"{safe_number}.pdf"


__all__ = ["build_receipt_pdf", "get_or_create_receipt_file", "RECEIPTS_DIR"]
