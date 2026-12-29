"""Document management service: secure upload, extraction, chunking, embedding, FAISS indexing.

Rules:
  * Only PDF files are accepted; the %PDF- magic header is verified (not just the extension).
  * Upload size is bounded by MAX_UPLOAD_MB; file names are sanitised and stored under
    random UUID names inside data/documents/uploads (no path traversal, no execution).
  * Duplicate files (same SHA-256) are rejected with 409 and the existing document id.
  * Extracted text is cleaned and chunked with page metadata; each chunk row gets a
    content hash and is embedded once (persistent embedding cache) and added to FAISS
    with its document_chunks.id as the vector id.
  * Deleting or reprocessing a document removes/replaces its FAISS vectors so removed
    documents can never be retrieved. Any failure during indexing triggers a rebuild
    from the database so the vector index remains consistent with processed chunks.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from backend.config import Config
from backend.database.db_connection import db
from backend.database.models import Document, DocumentChunk, User
from backend.services.serializers import iso
from backend.utils.errors import ApiError
from backend.utils.validators import clean_string, parse_bool, validate_academic_year
from rag_pipeline.document_loader import (
    DocumentExtractionError, compute_file_hash, extract_metadata_from_filename, extract_pdf,
    is_valid_pdf_bytes,
)
from rag_pipeline.embedding_generator import EmbeddingError, get_embedding_generator
from rag_pipeline.llm_generator import get_llm_generator
from rag_pipeline.text_chunker import chunk_pages
from rag_pipeline.text_cleaner import clean_pages
from rag_pipeline.vector_store import VectorStoreError, get_vector_store

logger = logging.getLogger(__name__)

ALLOWED_CATEGORIES: dict[str, str] = {
    "fee_structure": "Fee Structure",
    "fee_circular": "Fee Circular / Notice",
    "scholarship_policy": "Scholarship Policy",
    "refund_policy": "Refund Policy",
    "payment_guideline": "Payment Guidelines",
    "fee_brochure": "Fee Brochure",
    "academic_calendar": "Academic Calendar",
    "other": "Other",
}
MAX_FILENAME_LEN = 200


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _serialize(doc: Document, include_chunks: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": doc.id,
        "title": doc.title,
        "filename": doc.filename,
        "file_size": doc.file_size,
        "file_size_mb": round((doc.file_size or 0) / (1024 * 1024), 3),
        "category": doc.category,
        "category_label": ALLOWED_CATEGORIES.get(doc.category, doc.category),
        "academic_year": doc.academic_year,
        "department": doc.department,
        "uploaded_by": doc.uploaded_by,
        "uploader_name": doc.uploader.full_name if doc.uploader else None,
        "status": doc.status,
        "page_count": doc.page_count,
        "chunk_count": doc.chunk_count,
        "error_message": doc.error_message,
        "uploaded_at": iso(doc.uploaded_at),
        "processed_at": iso(doc.processed_at),
        "file_hash_short": (doc.file_hash or "")[:12],
        "chunks": [],
    }
    if include_chunks:
        data["chunks"] = [
            {
                "id": c.id, "chunk_index": c.chunk_index, "page_number": c.page_number,
                "content": c.content, "char_count": c.char_count, "token_count": c.token_count,
            }
            for c in sorted(doc.chunks, key=lambda c: c.chunk_index)
        ]
    return data


def list_documents() -> list[dict[str, Any]]:
    docs = db.session.query(Document).order_by(Document.uploaded_at.desc(), Document.id.desc()).all()
    return [_serialize(d) for d in docs]


def get_document(doc_id: int) -> Document:
    doc = db.session.get(Document, doc_id)
    if not doc:
        raise ApiError(404, "Document not found.", "DOCUMENT_NOT_FOUND")
    return doc


def get_document_detail(doc_id: int) -> dict[str, Any]:
    return _serialize(get_document(doc_id), include_chunks=True)


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------
def _sanitise_filename(filename: str | None) -> str:
    raw = (filename or "").replace("\\", "/").split("/")[-1].strip()
    raw = "".join(ch for ch in raw if ch.isprintable())
    cleaned = secure_filename(raw) or "document.pdf"
    if len(cleaned) > MAX_FILENAME_LEN:
        stem, dot, ext = cleaned.rpartition(".")
        cleaned = (stem[: MAX_FILENAME_LEN - len(ext) - 1] + dot + ext) if dot else cleaned[:MAX_FILENAME_LEN]
    return cleaned


def _validate_upload_metadata(form: dict[str, Any]) -> dict[str, Any]:
    category = str(form.get("category") or "fee_circular").strip().lower()
    if category not in ALLOWED_CATEGORIES:
        raise ApiError(
            422, "Invalid document category. Allowed: " + ", ".join(ALLOWED_CATEGORIES),
            "INVALID_CATEGORY", {"category": "invalid"},
        )
    academic_year_raw = form.get("academic_year")
    academic_year = None
    if academic_year_raw not in (None, ""):
        academic_year = validate_academic_year(academic_year_raw)
    department = clean_string(form.get("department"), "department", max_len=100, required=False) or None
    title = clean_string(form.get("title"), "title", max_len=200, required=False) or None
    return {"category": category, "academic_year": academic_year, "department": department, "title": title,
            "auto_process": parse_bool(form.get("auto_process"), True)}


def create_document_from_bytes(data: bytes, filename: str, *, title: str | None, category: str,
                               academic_year: str | None, department: str | None,
                               uploaded_by: int | None) -> Document:
    """Validate PDF bytes, de-duplicate by SHA-256, store safely and create a pending row."""
    if category not in ALLOWED_CATEGORIES:
        raise ApiError(422, "Invalid document category.", "INVALID_CATEGORY")
    max_bytes = Config.MAX_UPLOAD_MB * 1024 * 1024
    if not data:
        raise ApiError(422, "The uploaded file is empty.", "EMPTY_FILE")
    if len(data) > max_bytes:
        raise ApiError(413, f"File is too large. Maximum allowed size is {Config.MAX_UPLOAD_MB} MB.", "FILE_TOO_LARGE")
    if not is_valid_pdf_bytes(data):
        raise ApiError(422, "Only valid PDF files are accepted (missing %PDF header).", "INVALID_PDF")

    file_hash = compute_file_hash(data)
    existing = db.session.query(Document).filter(Document.file_hash == file_hash).first()
    if existing:
        raise ApiError(
            409, "This PDF has already been uploaded.", "DUPLICATE_DOCUMENT",
            {"document_id": existing.id, "title": existing.title, "status": existing.status},
        )

    display_name = _sanitise_filename(filename)
    if not display_name.lower().endswith(".pdf"):
        raise ApiError(422, "Only PDF documents (.pdf) can be uploaded.", "UNSUPPORTED_FILE_TYPE")
    stem = display_name[:-4].replace("_", " ").strip() or "Fee Document"
    doc_title = (title or "").strip()[:200] or stem[:200]

    Config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4().hex}.pdf"
    stored_path = (Config.UPLOAD_DIR / stored_filename).resolve()
    stored_path.write_bytes(data)

    doc = Document(
        title=doc_title, filename=display_name, stored_filename=stored_filename,
        file_path=str(stored_path), file_hash=file_hash, file_size=len(data), category=category,
        academic_year=academic_year, department=department, uploaded_by=uploaded_by, status="pending",
    )
    db.session.add(doc)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        try:
            stored_path.unlink(missing_ok=True)
        except OSError:
            pass
        existing = db.session.query(Document).filter(Document.file_hash == file_hash).first()
        raise ApiError(409, "This PDF has already been uploaded.", "DUPLICATE_DOCUMENT",
                       {"document_id": existing.id if existing else None})
    db.session.refresh(doc)
    return doc


def save_upload(file_storage: FileStorage | None, admin_user, form: dict[str, Any]) -> tuple[Document, bool]:
    """Validate and store an uploaded PDF, then optionally process it immediately."""
    if file_storage is None or not (file_storage.filename or "").strip():
        raise ApiError(400, "A PDF file is required (multipart field named 'file').", "FILE_REQUIRED")
    meta = _validate_upload_metadata(form)
    display_name = _sanitise_filename(file_storage.filename)
    if not display_name.lower().endswith(".pdf"):
        raise ApiError(422, "Only PDF documents (.pdf) can be uploaded.", "UNSUPPORTED_FILE_TYPE")
    max_bytes = Config.MAX_UPLOAD_MB * 1024 * 1024
    data = file_storage.stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ApiError(413, f"File is too large. Maximum allowed size is {Config.MAX_UPLOAD_MB} MB.", "FILE_TOO_LARGE")
    doc = create_document_from_bytes(
        data, display_name, title=meta["title"], category=meta["category"],
        academic_year=meta["academic_year"], department=meta["department"],
        uploaded_by=admin_user.id if admin_user else None,
    )
    return doc, bool(meta["auto_process"])


# ---------------------------------------------------------------------------
# Processing
# ---------------------------------------------------------------------------
def process_document(doc_id: int) -> dict[str, Any]:
    """Extract -> clean -> chunk -> embed -> add to FAISS for one document."""
    doc = get_document(doc_id)
    doc.status = "processing"
    doc.error_message = None
    db.session.commit()

    vector_touched = False
    try:
        extracted = extract_pdf(doc.file_path)
        cleaned_pages = clean_pages(extracted["pages"])
        if not cleaned_pages:
            raise DocumentExtractionError("No meaningful text remained after cleaning this PDF.")
        chunks = chunk_pages(cleaned_pages)
        if not chunks:
            raise DocumentExtractionError("No text chunks could be created from this PDF.")

        old_chunk_ids = [c.id for c in db.session.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).all()]
        generator = get_embedding_generator()
        store = get_vector_store()

        # Compute embeddings BEFORE touching the index/old rows (cache makes this cheap on retry).
        texts = [c["text"] for c in chunks]
        vectors = generator.encode(texts)
        if vectors.ndim != 2 or vectors.shape[0] != len(chunks):
            raise EmbeddingError("Embedding generator returned an unexpected shape.")

        if old_chunk_ids:
            vector_touched = True
            store.remove(old_chunk_ids)
        db.session.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete(synchronize_session=False)
        db.session.flush()

        new_chunks: list[DocumentChunk] = []
        for c in chunks:
            chunk = DocumentChunk(
                document_id=doc.id, chunk_index=c["chunk_index"], page_number=c["page_number"],
                content=c["text"], content_hash=c["content_hash"], char_count=c["char_count"],
                token_count=c["token_count"],
            )
            db.session.add(chunk)
            new_chunks.append(chunk)
        db.session.flush()  # assign primary keys

        vector_touched = True
        store.add([c.id for c in new_chunks], vectors)

        doc.status = "processed"
        doc.page_count = int(extracted["page_count"])
        doc.chunk_count = len(new_chunks)
        doc.processed_at = _now()
        doc.error_message = None
        db.session.commit()
        db.session.refresh(doc)
        return _serialize(doc, include_chunks=True)
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        message = str(exc)[:500] or type(exc).__name__
        logger.warning("Document %s processing failed: %s", doc_id, message)
        failed_doc = db.session.get(Document, doc_id)
        if failed_doc is not None:
            failed_doc.status = "failed"
            failed_doc.error_message = message
            failed_doc.processed_at = None
            try:
                db.session.commit()
            except Exception:  # noqa: BLE001
                db.session.rollback()
        if vector_touched:
            try:
                rebuild_index()
            except Exception as rebuild_exc:  # noqa: BLE001
                logger.error("Index rebuild after failure also failed: %s", rebuild_exc)
        if isinstance(exc, DocumentExtractionError):
            raise ApiError(422, f"Document processing failed: {message}", "DOCUMENT_PROCESSING_FAILED")
        if isinstance(exc, EmbeddingError):
            raise ApiError(503, f"Embedding model unavailable: {message}", "EMBEDDING_UNAVAILABLE")
        if isinstance(exc, VectorStoreError):
            raise ApiError(422, f"Vector index update failed: {message}", "DOCUMENT_PROCESSING_FAILED")
        raise ApiError(422, f"Document processing failed: {message}", "DOCUMENT_PROCESSING_FAILED")


# ---------------------------------------------------------------------------
# Index maintenance
# ---------------------------------------------------------------------------
def rebuild_index() -> dict[str, Any]:
    """Rebuild the FAISS index from all processed document chunks in PostgreSQL."""
    generator = get_embedding_generator()
    store = get_vector_store()
    rows = (
        db.session.query(DocumentChunk.id, DocumentChunk.content)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(Document.status == "processed")
        .order_by(DocumentChunk.id)
        .all()
    )
    generator.load()
    dim = int(generator.dim or 0)
    if dim <= 0:
        raise VectorStoreError("Embedding generator did not report a valid dimension.")
    if not rows:
        store.reset(dim, generator.model_name)
        return {"indexed_chunks": 0, "documents": 0, "dimension": dim, "embedding_model": generator.model_name}
    ids = [int(r.id) for r in rows]
    texts = [r.content for r in rows]
    vectors = generator.encode(texts)
    if vectors.ndim != 2 or vectors.shape[1] != dim:
        raise VectorStoreError(f"Embedding shape {getattr(vectors, 'shape', None)} does not match dimension {dim}.")
    store.reset(dim, generator.model_name)
    store.add(ids, vectors)
    doc_count = db.session.query(func.count(func.distinct(DocumentChunk.document_id))).join(
        Document, DocumentChunk.document_id == Document.id
    ).filter(Document.status == "processed").scalar() or 0
    return {"indexed_chunks": len(ids), "documents": int(doc_count), "dimension": dim,
            "embedding_model": generator.model_name}


def delete_document(doc_id: int) -> None:
    doc = get_document(doc_id)
    chunk_ids = [c.id for c in db.session.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).all()]
    if chunk_ids:
        try:
            get_vector_store().remove(chunk_ids)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not remove vectors for document %s: %s", doc_id, exc)
    file_path = Path(doc.file_path) if doc.file_path else None
    title = doc.title
    db.session.delete(doc)
    db.session.commit()
    if file_path is not None:
        try:
            file_path.unlink(missing_ok=True)
        except OSError as exc:  # noqa: BLE001
            logger.warning("Could not delete stored file for '%s': %s", title, exc)


def pipeline_status() -> dict[str, Any]:
    generator = get_embedding_generator()
    store = get_vector_store()
    llm = get_llm_generator()
    counts = dict(db.session.query(Document.status, func.count(Document.id)).group_by(Document.status).all())
    total_chunks = db.session.query(func.count(DocumentChunk.id)).scalar() or 0
    vector_info = store.status()
    vector_info["active_count"] = store.count if store.index_path.exists() else 0
    return {
        "embedding": generator.model_info(),
        "vector_store": vector_info,
        "llm": llm.status(),
        "documents": {
            "total": sum(counts.values()),
            "by_status": {k: int(v) for k, v in counts.items()},
            "total_chunks": int(total_chunks),
        },
    }


def ingest_sample_documents(admin_user: User | None = None, *, process: bool = True,
                            directory: str | Path | None = None) -> list[dict[str, Any]]:
    """Ingest every PDF in data/documents/samples (idempotent by file hash)."""
    folder = Path(directory) if directory else Config.DATA_DIR / "documents" / "samples"
    results: list[dict[str, Any]] = []
    if not folder.exists():
        return results
    for pdf_path in sorted(folder.glob("*.pdf")):
        try:
            data = pdf_path.read_bytes()
            file_hash = compute_file_hash(data)
            existing = db.session.query(Document).filter(Document.file_hash == file_hash).first()
            if existing:
                doc = existing
                if process and doc.status in ("pending", "failed"):
                    detail = process_document(doc.id)
                    results.append({"filename": pdf_path.name, "status": "processed", "document_id": doc.id,
                                    "chunks": detail["chunk_count"]})
                else:
                    results.append({"filename": pdf_path.name, "status": "skipped_existing",
                                    "document_id": doc.id, "doc_status": doc.status})
                continue
            hint = extract_metadata_from_filename(pdf_path.name)
            category = hint.get("category") or "fee_circular"
            if category not in ALLOWED_CATEGORIES:
                category = "fee_circular"
            doc = create_document_from_bytes(
                data, pdf_path.name, title=None, category=category,
                academic_year=hint.get("academic_year"), department=None,
                uploaded_by=admin_user.id if admin_user else None,
            )
            if process:
                detail = process_document(doc.id)
                results.append({"filename": pdf_path.name, "status": "processed", "document_id": doc.id,
                                "chunks": detail["chunk_count"]})
            else:
                results.append({"filename": pdf_path.name, "status": "uploaded", "document_id": doc.id})
        except ApiError as exc:
            db.session.rollback()
            results.append({"filename": pdf_path.name, "status": "failed", "error": exc.message})
        except Exception as exc:  # noqa: BLE001
            db.session.rollback()
            logger.exception("Unexpected failure ingesting %s", pdf_path.name)
            results.append({"filename": pdf_path.name, "status": "failed", "error": f"{type(exc).__name__}: {exc}"})
    return results
