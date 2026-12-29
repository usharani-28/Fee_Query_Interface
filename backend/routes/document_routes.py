"""Fee document endpoints: /api/documents/* (admin only).

Multipart upload field names: file (required PDF), title, category, academic_year,
department, auto_process (true/false, default true).
"""
from __future__ import annotations

from flask import Blueprint, g, request

from backend.database.db_connection import db
from backend.services import document_service
from backend.utils.auth import admin_required
from backend.utils.errors import ApiError, success
from backend.utils.validators import parse_bool

document_bp = Blueprint("documents", __name__, url_prefix="/api/documents")


@document_bp.post("/upload")
@admin_required
def upload():
    file = request.files.get("file")
    form = request.form
    doc, auto_process = document_service.save_upload(file, g.current_user, form)
    if not auto_process:
        return success({
            "document": document_service.get_document_detail(doc.id),
            "processed": False,
            "processing_error": None,
        }, "Document uploaded. Use the process endpoint to extract, chunk and index it.", 201)
    try:
        detail = document_service.process_document(doc.id)
        return success({"document": detail, "processed": True, "processing_error": None},
                       "Document uploaded and indexed successfully.", 201)
    except ApiError as exc:
        db.session.rollback()
        return success({
            "document": document_service.get_document_detail(doc.id),
            "processed": False,
            "processing_error": exc.message,
        }, "Document uploaded, but processing failed. Check the error message and try reprocessing.", 201)


@document_bp.get("")
@document_bp.get("/")
@admin_required
def list_documents():
    docs = document_service.list_documents()
    return success({
        "documents": docs,
        "total": len(docs),
        "pipeline": document_service.pipeline_status(),
    })


@document_bp.get("/pipeline/status")
@admin_required
def pipeline_status():
    return success(document_service.pipeline_status())


@document_bp.post("/rebuild-index")
@admin_required
def rebuild_index():
    result = document_service.rebuild_index()
    return success(result, f"Vector index rebuilt from {result['indexed_chunks']} processed chunk(s).")


@document_bp.get("/<int:document_id>")
@admin_required
def get_document(document_id: int):
    return success({"document": document_service.get_document_detail(document_id)})


@document_bp.post("/<int:document_id>/process")
@admin_required
def process_document(document_id: int):
    detail = document_service.process_document(document_id)
    return success({"document": detail}, "Document processed and indexed successfully.")


@document_bp.delete("/<int:document_id>")
@admin_required
def delete_document(document_id: int):
    document_service.delete_document(document_id)
    return success(None, "Document and its indexed chunks were deleted.")


__all__ = ["document_bp"]
