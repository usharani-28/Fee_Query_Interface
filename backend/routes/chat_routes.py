"""Shared chat endpoints: /api/chat/* (students and parents).

Role-specific aliases also exist under /api/student/chat/* and /api/parent/chat/*.
"""
from __future__ import annotations

from flask import Blueprint, g, request

from backend.controllers import chat_controller
from backend.database.models import ROLE_PARENT, ROLE_STUDENT
from backend.utils.auth import token_required
from backend.utils.errors import success
from backend.utils.validators import get_json_body

chat_bp = Blueprint("chat", __name__, url_prefix="/api/chat")


@chat_bp.post("/message")
@token_required(ROLE_STUDENT, ROLE_PARENT)
def send_message():
    return success(chat_controller.send_message(g.current_user, get_json_body()))


@chat_bp.get("/sessions")
@token_required(ROLE_STUDENT, ROLE_PARENT)
def list_sessions():
    return success(chat_controller.list_sessions(g.current_user, request.args.get("student_id")))


@chat_bp.post("/sessions")
@token_required(ROLE_STUDENT, ROLE_PARENT)
def create_session():
    body = request.get_json(silent=True) or {}
    return success(chat_controller.create_session(g.current_user, request.args.get("student_id"), body.get("title")), status=201)


@chat_bp.get("/sessions/<int:session_id>")
@token_required(ROLE_STUDENT, ROLE_PARENT)
def get_session(session_id: int):
    return success(chat_controller.get_session(g.current_user, session_id, request.args.get("student_id")))


@chat_bp.patch("/sessions/<int:session_id>")
@token_required(ROLE_STUDENT, ROLE_PARENT)
def rename_session(session_id: int):
    return success(chat_controller.rename_session(g.current_user, session_id, get_json_body()), "Chat session renamed.")


@chat_bp.delete("/sessions/<int:session_id>")
@token_required(ROLE_STUDENT, ROLE_PARENT)
def delete_session(session_id: int):
    chat_controller.delete_session(g.current_user, session_id)
    return success(None, "Chat session deleted.")


@chat_bp.get("/history")
@token_required(ROLE_STUDENT, ROLE_PARENT)
def history():
    return success(chat_controller.history(g.current_user, request.args.get("student_id")))


@chat_bp.get("/suggestions")
@token_required(ROLE_STUDENT, ROLE_PARENT)
def suggestions():
    return success(chat_controller.suggestions(g.current_user, request.args.get("student_id"),
                                               language=request.args.get("language")))


__all__ = ["chat_bp"]
