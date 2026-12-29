"""PDF loading and metadata extraction using PyMuPDF (fitz)."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

MAX_PDF_PAGES = 400


class DocumentExtractionError(Exception):
    """Raised when a PDF cannot be read or contains no extractable text."""


def compute_file_hash(data: bytes | str | Path) -> str:
    if isinstance(data, (bytes, bytearray)):
        return hashlib.sha256(data).hexdigest()
    sha = hashlib.sha256()
    with open(data, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            sha.update(chunk)
    return sha.hexdigest()


def is_valid_pdf_bytes(data: bytes) -> bool:
    """Check the %PDF- magic header within the first kilobyte."""
    if not data or len(data) < 64:
        return False
    return b"%PDF-" in data[:1024]


def extract_pdf(path: str | Path) -> dict[str, Any]:
    """Extract per-page text and document metadata from a PDF.

    Raises DocumentExtractionError for encrypted, corrupt, empty or scanned
    (image-only) PDFs. OCR is intentionally not supported - the system never
    guesses fee details from unreadable documents.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise DocumentExtractionError("PDF file not found on disk.")
    try:
        doc = fitz.open(file_path)
    except Exception as exc:  # noqa: BLE001
        raise DocumentExtractionError(f"Unable to open PDF: {exc}") from exc

    try:
        if doc.needs_pass:
            raise DocumentExtractionError("PDF is password-protected/encrypted and cannot be processed.")
        if doc.page_count == 0:
            raise DocumentExtractionError("PDF contains no pages.")
        if doc.page_count > MAX_PDF_PAGES:
            raise DocumentExtractionError(f"PDF has too many pages ({doc.page_count}); limit is {MAX_PDF_PAGES}.")
        pages: list[dict[str, Any]] = []
        empty_pages = 0
        for index in range(doc.page_count):
            page = doc.load_page(index)
            text = page.get_text("text") or ""
            if len(text.strip()) < 10:
                empty_pages += 1
            pages.append({"page_number": index + 1, "text": text})
        metadata = dict(doc.metadata or {})
        total_chars = sum(len(p["text"].strip()) for p in pages)
        if total_chars < 20:
            raise DocumentExtractionError(
                "No extractable text found in this PDF (it may be a scanned image). "
                "OCR is not supported, so the document was not indexed."
            )
        return {
            "pages": pages,
            "page_count": doc.page_count,
            "non_empty_pages": doc.page_count - empty_pages,
            "char_count": total_chars,
            "metadata": {
                "title": metadata.get("title") or "",
                "author": metadata.get("author") or "",
                "subject": metadata.get("subject") or "",
                "creator": metadata.get("creator") or "",
                "producer": metadata.get("producer") or "",
            },
            "extraction_method": "pymupdf_text",
        }
    finally:
        doc.close()


def load_text_file(path: str | Path) -> dict[str, Any]:
    """Load a plain UTF-8 text file as a single-page document (for tests/samples)."""
    text = Path(path).read_text(encoding="utf-8")
    return {
        "pages": [{"page_number": 1, "text": text}],
        "page_count": 1,
        "non_empty_pages": 1,
        "char_count": len(text),
        "metadata": {},
        "extraction_method": "plain_text",
    }


def extract_metadata_from_filename(filename: str) -> dict[str, str | None]:
    """Best-effort academic year and category hints from a filename."""
    stem = re.sub(r"\.[A-Za-z0-9]+$", "", filename or "").lower().replace("_", " ")
    match = re.search(r"(20\d{2})\s*[-–/]\s*(\d{2,4})", stem)
    academic_year = None
    if match:
        start, end = match.group(1), match.group(2)
        academic_year = f"{start}-{start[:2] + end}" if len(end) == 2 else f"{start}-{end}"
    category = "fee_circular"
    for keyword, value in (
        ("scholarship", "scholarship_policy"), ("refund", "refund_policy"),
        ("payment", "payment_guideline"), ("guideline", "payment_guideline"),
        ("brochure", "fee_brochure"), ("fee structure", "fee_structure"),
        ("calendar", "academic_calendar"), ("circular", "fee_circular"),
    ):
        if keyword in stem:
            category = value
            break
    return {"academic_year": academic_year, "category": category}


__all__ = [
    "DocumentExtractionError", "compute_file_hash", "is_valid_pdf_bytes", "extract_pdf",
    "load_text_file", "extract_metadata_from_filename", "MAX_PDF_PAGES",
]
