"""Authentication endpoints: /api/auth/* (student self-registration/login + shared session)."""
from __future__ import annotations

from flask import Blueprint, g

from backend.services import auth_service
from backend.utils.auth import authenticated, token_required
from backend.utils.errors import ApiError, success
from backend.utils.rate_limit import rate_limit
from backend.utils.validators import get_json_body

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.post("/register")
@rate_limit(10, 60, "auth-register")
def register():
    """Student self-registration, verified against the administrator-managed roster."""
    payload = auth_service.register_student(get_json_body())
    return success(payload, "Student account registered successfully.", 201)


@auth_bp.post("/login")
@rate_limit(15, 60, "auth-login-student")
def login():
    payload = auth_service.login(get_json_body(), required_role="student")
    return success(payload, "Logged in successfully.")


@auth_bp.post("/logout")
@authenticated
def logout():
    auth_service.logout(g.current_user)
    return success(None, "Logged out successfully. All tokens for this account have been revoked.")


@auth_bp.get("/me")
@authenticated
def me():
    user = g.current_user
    return success({"user": auth_service.user_payload(user)})


@auth_bp.put("/me")
@authenticated
def update_me():
    user = g.current_user
    payload = auth_service.update_profile(user, get_json_body())
    return success({"user": payload}, "Profile updated successfully.")


@auth_bp.post("/me/password")
@rate_limit(10, 60, "auth-change-password")
@authenticated
def change_password():
    user = g.current_user
    payload = auth_service.change_password(user, get_json_body())
    return success(payload, payload.get("message", "Password changed successfully."))


@auth_bp.post("/change-password")
@rate_limit(10, 60, "auth-change-password")
@authenticated
def change_password_alias():
    return change_password()


@auth_bp.get("/session")
@authenticated
def session_info():
    """Return the current user and client-side expiry hint (token itself is not echoed)."""
    from backend.config import Config

    user = g.current_user
    return success({
        "user": auth_service.user_payload(user),
        "token_type": "Bearer",
        "expires_in_hours": int(Config.JWT_EXPIRES_HOURS),
    })


__all__ = ["auth_bp"]
