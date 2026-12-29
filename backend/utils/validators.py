"""Input validation helpers that raise ApiError with clear messages."""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from backend.utils.errors import ApiError

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
ROLL_RE = re.compile(r"^[A-Za-z0-9]{4,30}$")
PHONE_RE = re.compile(r"^[0-9+\-\s]{6,20}$")
ACADEMIC_YEAR_RE = re.compile(r"^\d{4}-\d{2,4}$")

WEAK_PASSWORDS = {
    "password", "password123", "12345678", "123456789", "qwerty123", "admin123", "letmein",
    "welcome1", "changeme", "iloveyou", "abc12345", "fee12345", "student123", "parent123",
}


def get_json_body() -> dict[str, Any]:
    from flask import request

    data = request.get_json(silent=True)
    if data is None or not isinstance(data, dict):
        raise ApiError(400, "Request body must be a JSON object.", "INVALID_JSON")
    return data


def clean_string(value: Any, field: str, *, min_len: int = 1, max_len: int = 255, required: bool = True) -> str:
    if value is None:
        if required:
            raise ApiError(422, f"'{field}' is required.", "VALIDATION_ERROR", {field: "required"})
        return ""
    if not isinstance(value, (str, int, float)):
        raise ApiError(422, f"'{field}' must be a string.", "VALIDATION_ERROR", {field: "invalid_type"})
    cleaned = " ".join(str(value).strip().split())
    if required and not cleaned:
        raise ApiError(422, f"'{field}' is required.", "VALIDATION_ERROR", {field: "required"})
    if cleaned and len(cleaned) < min_len:
        raise ApiError(422, f"'{field}' must be at least {min_len} characters.", "VALIDATION_ERROR", {field: "too_short"})
    if len(cleaned) > max_len:
        raise ApiError(422, f"'{field}' must be at most {max_len} characters.", "VALIDATION_ERROR", {field: "too_long"})
    return cleaned


def require_fields(data: dict, fields: list[str]) -> None:
    missing = [f for f in fields if data.get(f) in (None, "") or (isinstance(data.get(f), str) and not data[f].strip())]
    if missing:
        raise ApiError(422, "Missing required field(s): " + ", ".join(missing), "VALIDATION_ERROR", {"missing": missing})


def validate_email(value: Any, field: str = "email") -> str:
    email = clean_string(value, field, max_len=255).lower()
    if not EMAIL_RE.match(email):
        raise ApiError(422, f"'{field}' must be a valid email address.", "VALIDATION_ERROR", {field: "invalid_email"})
    return email


def validate_password(value: Any, field: str = "password") -> str:
    if not isinstance(value, str):
        raise ApiError(422, f"'{field}' is required.", "VALIDATION_ERROR", {field: "required"})
    if len(value) < 8 or len(value) > 128:
        raise ApiError(422, "Password must be between 8 and 128 characters.", "WEAK_PASSWORD", {field: "length"})
    if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        raise ApiError(422, "Password must include at least one letter and one digit.", "WEAK_PASSWORD", {field: "complexity"})
    if value.lower() in WEAK_PASSWORDS:
        raise ApiError(422, "This password is too common. Please choose a stronger password.", "WEAK_PASSWORD", {field: "common"})
    return value


def validate_int(value: Any, field: str, *, minimum: int | None = None, maximum: int | None = None) -> int:
    if isinstance(value, bool):
        raise ApiError(422, f"'{field}' must be an integer.", "VALIDATION_ERROR", {field: "invalid"})
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ApiError(422, f"'{field}' must be an integer.", "VALIDATION_ERROR", {field: "invalid"})
    if minimum is not None and number < minimum:
        raise ApiError(422, f"'{field}' must be at least {minimum}.", "VALIDATION_ERROR", {field: "too_small"})
    if maximum is not None and number > maximum:
        raise ApiError(422, f"'{field}' must be at most {maximum}.", "VALIDATION_ERROR", {field: "too_large"})
    return number


def validate_decimal(value: Any, field: str, *, minimum: Decimal | None = None, maximum: Decimal | None = None) -> Decimal:
    if isinstance(value, bool) or value in (None, ""):
        raise ApiError(422, f"'{field}' is required.", "VALIDATION_ERROR", {field: "required"})
    try:
        number = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ApiError(422, f"'{field}' must be a valid amount.", "VALIDATION_ERROR", {field: "invalid"})
    if minimum is not None and number < minimum:
        raise ApiError(422, f"'{field}' must be at least {minimum}.", "VALIDATION_ERROR", {field: "too_small"})
    if maximum is not None and number > maximum:
        raise ApiError(422, f"'{field}' must be at most {maximum}.", "VALIDATION_ERROR", {field: "too_large"})
    return number


def validate_date(value: Any, field: str, *, required: bool = True) -> date | None:
    if value in (None, ""):
        if required:
            raise ApiError(422, f"'{field}' is required.", "VALIDATION_ERROR", {field: "required"})
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        raise ApiError(422, f"'{field}' must be a date in YYYY-MM-DD format.", "VALIDATION_ERROR", {field: "invalid_date"})


def validate_academic_year(value: Any, field: str = "academic_year") -> str:
    year = clean_string(value, field, max_len=20)
    if not ACADEMIC_YEAR_RE.match(year):
        raise ApiError(422, "Academic year must look like 2026-2027 or 2026-27.", "VALIDATION_ERROR", {field: "format"})
    start = int(year[:4])
    end_part = year.split("-")[1]
    end = int(end_part) if len(end_part) == 4 else int(str(start)[:2] + end_part)
    if end != start + 1:
        raise ApiError(422, "Academic year must span two consecutive years (e.g. 2026-2027).", "VALIDATION_ERROR", {field: "range"})
    return year


def validate_phone(value: Any, field: str = "phone", *, required: bool = False) -> str | None:
    if value in (None, ""):
        if required:
            raise ApiError(422, f"'{field}' is required.", "VALIDATION_ERROR", {field: "required"})
        return None
    phone = str(value).strip()
    if not PHONE_RE.match(phone):
        raise ApiError(422, "Phone number contains invalid characters.", "VALIDATION_ERROR", {field: "format"})
    return phone


def validate_roll_number(value: Any) -> str:
    roll = clean_string(value, "roll_number", min_len=4, max_len=30).upper()
    if not ROLL_RE.match(roll):
        raise ApiError(422, "Roll number may contain only letters and digits (4-30 characters).", "VALIDATION_ERROR", {"roll_number": "format"})
    return roll


def validate_semester(value: Any) -> int:
    return validate_int(value, "semester", minimum=1, maximum=10)


def validate_year_of_study(value: Any) -> int:
    return validate_int(value, "year_of_study", minimum=1, maximum=5)


def parse_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}
