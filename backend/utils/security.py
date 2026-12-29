"""Password hashing, password generation, invitation codes and JWT helpers."""
from __future__ import annotations

import hashlib
import secrets
import string
from datetime import datetime, timedelta, timezone

import jwt
from flask import current_app
from werkzeug.security import check_password_hash, generate_password_hash

from backend.utils.errors import ApiError

_ALPHABET = string.ascii_letters + string.digits
_PASSWORD_SYMBOLS = "@#%+=_-"
_AMBIGUOUS = "O0oIl1"


def hash_password(password: str) -> str:
    """Hash a password with scrypt (Werkzeug default, salted)."""
    return generate_password_hash(password, method="scrypt")


def verify_password(password_hash: str | None, password: str | None) -> bool:
    if not password_hash or not password or not isinstance(password, str):
        return False
    try:
        return check_password_hash(password_hash, password)
    except (ValueError, TypeError):
        return False


def generate_password(length: int = 14) -> str:
    """Cryptographically secure readable password containing upper, lower, digit, symbol."""
    length = max(length, 10)
    safe_letters = "".join(c for c in _ALPHABET if c not in _AMBIGUOUS)
    while True:
        core_len = length - 4
        core = "".join(secrets.choice(safe_letters) for _ in range(core_len))
        candidate = (
            secrets.choice(string.ascii_uppercase.replace("O", "").replace("I", ""))
            + secrets.choice(string.ascii_lowercase.replace("o", "").replace("l", ""))
            + secrets.choice("23456789")
            + secrets.choice(_PASSWORD_SYMBOLS)
            + core
        )
        chars = list(candidate)
        # Fisher-Yates shuffle with secrets
        for i in range(len(chars) - 1, 0, -1):
            j = secrets.randbelow(i + 1)
            chars[i], chars[j] = chars[j], chars[i]
        password = "".join(chars)
        if any(c.islower() for c in password) and any(c.isupper() for c in password) and any(c.isdigit() for c in password):
            return password


def generate_invitation_code() -> str:
    return secrets.token_urlsafe(24)


def hash_invitation_code(code: str) -> str:
    return hashlib.sha256((code or "").strip().encode("utf-8")).hexdigest()


def create_access_token(user) -> tuple[str, datetime]:
    """Create a signed JWT bound to the user's role and token_version."""
    expires_in = timedelta(hours=int(current_app.config.get("JWT_EXPIRES_HOURS", 12)))
    now = datetime.now(timezone.utc)
    expires_at = now + expires_in
    payload = {
        "sub": str(user.id),
        "role": user.role_name,
        "tv": user.token_version,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": secrets.token_hex(12),
    }
    token = jwt.encode(payload, current_app.config["JWT_SECRET_KEY"], algorithm=current_app.config.get("JWT_ALGORITHM", "HS256"))
    return token, expires_at


def decode_access_token(token: str) -> dict:
    try:
        payload = jwt.decode(
            token,
            current_app.config["JWT_SECRET_KEY"],
            algorithms=[current_app.config.get("JWT_ALGORITHM", "HS256")],
            options={"require": ["exp", "iat", "sub", "role"]},
        )
        return payload
    except jwt.ExpiredSignatureError:
        raise ApiError(401, "Your session has expired. Please log in again.", "TOKEN_EXPIRED")
    except jwt.InvalidTokenError:
        raise ApiError(401, "Invalid authentication token. Please log in again.", "INVALID_TOKEN")


def revoke_user_tokens(user) -> None:
    """Invalidate every previously issued token for this user."""
    user.token_version = int(user.token_version or 0) + 1
