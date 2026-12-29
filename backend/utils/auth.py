"""JWT authentication / role authorization decorators."""
from __future__ import annotations

from functools import wraps

from flask import g, request

from backend.database.db_connection import db
from backend.database.models import ROLE_ADMIN, ROLE_PARENT, ROLE_STUDENT, User
from backend.utils.errors import ApiError
from backend.utils.security import decode_access_token


def authenticate_request() -> User:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise ApiError(401, "Authentication required. Please log in.", "AUTH_REQUIRED")
    token = header[7:].strip()
    if not token:
        raise ApiError(401, "Authentication required. Please log in.", "AUTH_REQUIRED")
    payload = decode_access_token(token)
    try:
        user_id = int(payload.get("sub"))
    except (TypeError, ValueError):
        raise ApiError(401, "Invalid authentication token.", "INVALID_TOKEN")
    user = db.session.get(User, user_id)
    if user is None:
        raise ApiError(401, "Account no longer exists. Please log in again.", "INVALID_TOKEN")
    if not user.is_active:
        raise ApiError(403, "Your account has been deactivated. Please contact the administrator.", "ACCOUNT_INACTIVE")
    if payload.get("role") != user.role_name:
        raise ApiError(401, "Invalid authentication token.", "INVALID_TOKEN")
    if int(payload.get("tv", -1)) != int(user.token_version or 0):
        raise ApiError(401, "Your session has been revoked. Please log in again.", "SESSION_REVOKED")
    return user


def token_required(*roles: str):
    """Require a valid, active token; optionally restrict to given roles."""
    allowed = set(roles)

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = authenticate_request()
            if allowed and user.role_name not in allowed:
                raise ApiError(403, "You do not have permission to access this resource.", "FORBIDDEN")
            g.current_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def student_required(fn):
    return token_required(ROLE_STUDENT)(fn)


def parent_required(fn):
    return token_required(ROLE_PARENT)(fn)


def admin_required(fn):
    return token_required(ROLE_ADMIN)(fn)


def authenticated(fn):
    return token_required()(fn)
