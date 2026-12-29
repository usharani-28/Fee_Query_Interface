"""Chat controller shared by student and parent chat endpoints.

Every chat session is owned by one user and bound to one authorized student.
Students are always bound to their own profile; parents must select one of
their linked children (multi-child supported). Requests referencing another
user's session or an unlinked student return 403/404 without disclosing data.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import func

from backend.database.db_connection import db
from backend.database.models import (
    ChatMessage, ChatSession, ROLE_PARENT, ROLE_STUDENT, User,
)
from backend.services.access_control import (
    get_parent_profile, get_student_profile, resolve_parent_student,
)
from backend.services.query_service import answer_query
from backend.services.serializers import iso, serialize_student
from backend.utils.errors import ApiError
from backend.utils.validators import clean_string, get_json_body, validate_int

MAX_MESSAGE_LEN = 2000


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _resolve_chat_student(user: User, student_id_raw: Any):
    if user.role_name == ROLE_STUDENT:
        own = get_student_profile(user)
        if student_id_raw not in (None, ""):
            sid = validate_int(student_id_raw, "student_id", minimum=1)
            if sid != own.id:
                raise ApiError(403, "You can only chat about your own fee records.", "STUDENT_ACCESS_DENIED")
        return own
    if user.role_name == ROLE_PARENT:
        parent = get_parent_profile(user)
        return resolve_parent_student(parent, student_id_raw)
    raise ApiError(403, "The fee assistant chat is available to students and parents only.", "FORBIDDEN")


def _message_dict(message: ChatMessage) -> dict[str, Any]:
    return {
        "id": message.id,
        "session_id": message.session_id,
        "role": message.role,
        "content": message.content,
        "language": message.language,
        "sources": message.sources or [],
        "meta": message.meta or {},
        "created_at": iso(message.created_at),
    }


def _session_summary(session: ChatSession) -> dict[str, Any]:
    messages = list(session.messages or [])
    last = messages[-1] if messages else None
    student = session.student
    return {
        "id": session.id,
        "title": session.title,
        "language": session.language,
        "student_id": session.student_id,
        "student_name": student.user.full_name if student and student.user else None,
        "student_roll_number": student.roll_number if student else None,
        "message_count": len(messages),
        "last_message": (last.content[:120] if last else None),
        "last_message_role": last.role if last else None,
        "created_at": iso(session.created_at),
        "updated_at": iso(session.updated_at),
    }


def _session_detail(session: ChatSession) -> dict[str, Any]:
    data = _session_summary(session)
    data["messages"] = [_message_dict(m) for m in session.messages]
    return data


def _get_owned_session(user: User, session_id: int) -> ChatSession:
    session = db.session.get(ChatSession, session_id)
    if session is None or session.user_id != user.id:
        raise ApiError(404, "Chat session not found.", "CHAT_SESSION_NOT_FOUND")
    return session


def _require_bound(session: ChatSession, student) -> ChatSession:
    if session.student_id != student.id:
        raise ApiError(404, "Chat session not found.", "CHAT_SESSION_NOT_FOUND")
    return session


def _student_short(student) -> dict[str, Any]:
    return {
        "id": student.id, "roll_number": student.roll_number,
        "full_name": student.user.full_name if student.user else "",
        "department": student.department,
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
def list_sessions(user: User, student_id_raw: Any = None) -> dict[str, Any]:
    student = _resolve_chat_student(user, student_id_raw)
    sessions = (
        db.session.query(ChatSession)
        .filter(ChatSession.user_id == user.id, ChatSession.student_id == student.id)
        .order_by(ChatSession.updated_at.desc(), ChatSession.id.desc())
        .all()
    )
    return {
        "student": _student_short(student),
        "sessions": [_session_summary(s) for s in sessions],
        "total": len(sessions),
    }


def create_session(user: User, student_id_raw: Any = None, title: str | None = None) -> dict[str, Any]:
    student = _resolve_chat_student(user, student_id_raw)
    clean_title = clean_string(title or "New conversation", "title", max_len=150) or "New conversation"
    session = ChatSession(user_id=user.id, student_id=student.id, title=clean_title[:150], language=None)
    db.session.add(session)
    db.session.commit()
    db.session.refresh(session)
    return {"session": _session_detail(session), "student": _student_short(student)}


def get_session(user: User, session_id: int, student_id_raw: Any = None) -> dict[str, Any]:
    student = _resolve_chat_student(user, student_id_raw)
    session = _require_bound(_get_owned_session(user, session_id), student)
    return {"session": _session_detail(session), "student": _student_short(student)}


def rename_session(user: User, session_id: int, data: dict[str, Any]) -> dict[str, Any]:
    session = _get_owned_session(user, session_id)
    title = clean_string(data.get("title"), "title", min_len=1, max_len=150)
    session.title = title
    db.session.commit()
    db.session.refresh(session)
    return {"session": _session_summary(session)}


def delete_session(user: User, session_id: int) -> None:
    session = _get_owned_session(user, session_id)
    db.session.delete(session)
    db.session.commit()


def history(user: User, student_id_raw: Any = None) -> dict[str, Any]:
    student = _resolve_chat_student(user, student_id_raw)
    sessions = (
        db.session.query(ChatSession)
        .filter(ChatSession.user_id == user.id, ChatSession.student_id == student.id)
        .order_by(ChatSession.updated_at.desc(), ChatSession.id.desc())
        .limit(50)
        .all()
    )
    detailed = []
    for s in sessions:
        item = _session_summary(s)
        item["messages"] = [_message_dict(m) for m in s.messages]
        detailed.append(item)
    total_messages = sum(item["message_count"] for item in detailed)
    return {
        "student": _student_short(student),
        "sessions": detailed,
        "total_sessions": len(detailed),
        "total_messages": total_messages,
    }


def send_message(user: User, data: dict[str, Any] | None = None) -> dict[str, Any]:
    data = data if data is not None else get_json_body()
    message = clean_string(data.get("message"), "message", min_len=1, max_len=MAX_MESSAGE_LEN)
    session_id_raw = data.get("session_id")
    student_id_raw = data.get("student_id")

    session: ChatSession | None = None
    if session_id_raw not in (None, ""):
        session_id = validate_int(session_id_raw, "session_id", minimum=1)
        session = _get_owned_session(user, session_id)
        # A parent resuming a session may omit student_id: the session is bound to one child.
        if student_id_raw in (None, "") and user.role_name == ROLE_PARENT:
            student_id_raw = session.student_id
    student = _resolve_chat_student(user, student_id_raw)

    if session is not None:
        _require_bound(session, student)
        was_empty = len(session.messages) == 0
    else:
        was_empty = True
        session = ChatSession(
            user_id=user.id, student_id=student.id, title=message[:80] or "New conversation", language=None,
        )
        db.session.add(session)
        db.session.commit()
        db.session.refresh(session)

    # Grounded answer (records + document retrieval, LLM or deterministic fallback).
    result = answer_query(user, message, student=student, session_id=session.id, log_query=True)

    db.session.add(ChatMessage(
        session_id=session.id, role="user", content=message, language=result["language"],
        sources=[], meta={"detected_language": result["language"], "is_code_mixed": result["detection"]["is_code_mixed"]},
    ))
    suggested = result.get("suggested_questions") or []
    db.session.add(ChatMessage(
        session_id=session.id, role="assistant", content=result["answer"], language=result["language"],
        sources=result["sources"], meta={
            "grounded": result["grounded"], "provider": result["provider"],
            "generation_mode": result["generation_mode"], "response_time_ms": result["response_time_ms"],
            "records_used": result["records_used"], "documents_used": result["documents_used"],
            "fallback_kind": result.get("fallback_kind"), "suggested_questions": suggested,
            "intents": result["intents"], "llm_error": result.get("llm_error"),
            "retrieval_error": result.get("retrieval_error"),
        },
    ))
    if was_empty or session.title in ("New conversation", "", None):
        session.title = message[:80]
    session.language = result["language"]
    from datetime import datetime, timezone

    session.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    db.session.refresh(session)
    user_message = session.messages[-2]
    assistant_message = session.messages[-1]

    return {
        "session_id": session.id,
        "session": _session_summary(session),
        "user_message": _message_dict(user_message),
        "assistant_message": _message_dict(assistant_message),
        "answer": result["answer"],
        "sources": result["sources"],
        "language": result["language"],
        "base_language": result["base_language"],
        "detected_language": result["detected_language"],
        "detection": result["detection"],
        "nlp": result["nlp"],
        "intents": result["intents"],
        "grounded": result["grounded"],
        "provider": result["provider"],
        "generation_mode": result["generation_mode"],
        "llm_error": result.get("llm_error"),
        "retrieval_error": result.get("retrieval_error"),
        "records_used": result["records_used"],
        "documents_used": result["documents_used"],
        "retrieval_scores": result["retrieval_scores"],
        "response_time_ms": result["response_time_ms"],
        "suggested_questions": suggested,
    }


def suggestions(user: User, student_id_raw: Any = None, language: str | None = None) -> dict[str, Any]:
    student = _resolve_chat_student(user, student_id_raw)
    from backend.services.response_service import suggested_questions
    from multilingual.language_mapper import normalize_language_code

    base = normalize_language_code(language) if language else "en"
    if base not in ("en", "te", "hi", "ta"):
        base = "en"
    return {"student": _student_short(student), "language": base, "suggested_questions": suggested_questions(base)}


__all__ = [
    "list_sessions", "create_session", "get_session", "rename_session", "delete_session", "history",
    "send_message", "suggestions",
]
