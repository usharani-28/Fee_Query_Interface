"""Multilingual NLP utility endpoints: /api/language/detect and /api/language/normalize.

These are public utility endpoints (no user data involved) with rate limiting.
"""
from __future__ import annotations

from flask import Blueprint

from multilingual import process_query
from backend.utils.errors import ApiError, success
from backend.utils.rate_limit import rate_limit
from backend.utils.validators import get_json_body

language_bp = Blueprint("language", __name__, url_prefix="/api/language")

MAX_TEXT_LEN = 4000


def _validate_text(data: dict) -> str:
    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ApiError(422, "'text' is required and must be a non-empty string.", "VALIDATION_ERROR", {"text": "required"})
    text = text.strip()
    if len(text) > MAX_TEXT_LEN:
        raise ApiError(422, f"'text' must be at most {MAX_TEXT_LEN} characters.", "VALIDATION_ERROR", {"text": "too_long"})
    return text


def _analysis_payload(nlp: dict) -> dict:
    detection = nlp["detection"]
    return {
        "original": nlp["original"],
        "normalized": nlp["normalized"],
        "language": nlp["language"],
        "base_language": nlp["base_language"],
        "label": detection["label"],
        "name": detection["name"],
        "native_name": detection["native_name"],
        "script": detection["script"],
        "confidence": detection["confidence"],
        "is_code_mixed": detection["is_code_mixed"],
        "is_romanized": detection["is_romanized"],
        "mixed_languages": detection.get("mixed_languages", []),
        "language_scores": detection.get("language_scores", {}),
        "response_language_name": detection["response_language_name"],
        "tokens": nlp["tokens"],
        "token_details": nlp["token_details"],
        "entities": nlp["entities"],
        "token_stats": nlp["token_stats"],
        "english_hint": nlp["english_hint"],
        "translation": nlp["translation"],
        "romanized": nlp["romanized"],
        "native_transliteration": nlp["native_transliteration"],
        "limitations": nlp["limitations"],
    }


@language_bp.post("/detect")
@rate_limit(180, 60, "language-detect")
def detect():
    nlp = process_query(_validate_text(get_json_body()))
    return success(_analysis_payload(nlp), "Language detected.")


@language_bp.post("/normalize")
@rate_limit(180, 60, "language-normalize")
def normalize():
    nlp = process_query(_validate_text(get_json_body()))
    payload = _analysis_payload(nlp)
    payload["normalization_changes"] = nlp["normalization_changes"]
    return success(payload, "Text normalized, tokenized and analyzed.")


__all__ = ["language_bp"]
