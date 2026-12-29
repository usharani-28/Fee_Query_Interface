"""Language metadata, Unicode script ranges and code mapping helpers."""
from __future__ import annotations

from typing import Any

SUPPORTED_LANGUAGES: dict[str, dict[str, Any]] = {
    "en": {
        "code": "en", "name": "English", "native_name": "English", "script": "Latin",
        "gemini_name": "English", "speech_code": "en-IN", "dir": "ltr",
    },
    "te": {
        "code": "te", "name": "Telugu", "native_name": "తెలుగు", "script": "Telugu",
        "gemini_name": "Telugu (Telugu script)", "speech_code": "te-IN", "dir": "ltr",
    },
    "hi": {
        "code": "hi", "name": "Hindi", "native_name": "हिन्दी", "script": "Devanagari",
        "gemini_name": "Hindi (Devanagari script)", "speech_code": "hi-IN", "dir": "ltr",
    },
    "ta": {
        "code": "ta", "name": "Tamil", "native_name": "தமிழ்", "script": "Tamil",
        "gemini_name": "Tamil (Tamil script)", "speech_code": "ta-IN", "dir": "ltr",
    },
}

MIXED_LANGUAGE_INFO: dict[str, Any] = {
    "code": "mixed", "name": "Code-mixed", "native_name": "Code-mixed", "script": "Mixed",
    "gemini_name": "the same code-mixed style", "speech_code": "en-IN", "dir": "ltr",
}

# Unicode blocks used for script detection.
SCRIPT_RANGES: dict[str, tuple[int, int]] = {
    "latin": (0x0041, 0x024F),
    "devanagari": (0x0900, 0x097F),
    "bengali": (0x0980, 0x09FF),
    "tamil": (0x0B80, 0x0BFF),
    "telugu": (0x0C00, 0x0C7F),
    "kannada": (0x0C80, 0x0CFF),
    "malayalam": (0x0D00, 0x0D7F),
}

SCRIPT_TO_LANGUAGE = {
    "latin": "en",
    "devanagari": "hi",
    "tamil": "ta",
    "telugu": "te",
}

LANGUAGE_TO_SCRIPT = {
    "en": "latin",
    "hi": "devanagari",
    "ta": "tamil",
    "te": "telugu",
}

# Fallback map if a script that we do not support appears.
UNSUPPORTED_SCRIPT_FALLBACK = {
    "bengali": "bn", "kannada": "kn", "malayalam": "ml",
}

NATIVE_DIGIT_ZERO = {
    "devanagari": 0x0966, "tamil": 0x0BE6, "telugu": 0x0C66,
}

LANGUAGE_ALIASES = {
    "english": "en", "en-us": "en", "eng": "en", "en-in": "en",
    "telugu": "te", "tel": "te", "te-in": "te",
    "hindi": "hi", "hin": "hi", "hi-in": "hi",
    "tamil": "ta", "tam": "ta", "ta-in": "ta",
    "code-mixed": "mixed", "codemixed": "mixed", "mixed": "mixed", "tanglish": "ta", "hinglish": "hi", "teluglish": "te",
}


def normalize_language_code(code: str | None, default: str = "en") -> str:
    if not code:
        return default
    return LANGUAGE_ALIASES.get(code.strip().lower(), code.strip().lower())


def get_language_info(code: str | None) -> dict[str, Any]:
    code = normalize_language_code(code)
    if code == "mixed":
        return dict(MIXED_LANGUAGE_INFO)
    return dict(SUPPORTED_LANGUAGES.get(code, SUPPORTED_LANGUAGES["en"]))


def is_supported_language(code: str | None) -> bool:
    return normalize_language_code(code) in {*SUPPORTED_LANGUAGES, "mixed"}


def get_script(language: str | None) -> str:
    lang = normalize_language_code(language)
    return LANGUAGE_TO_SCRIPT.get(lang, "latin")


def script_of_char(char: str) -> str:
    cp = ord(char)
    for name, (start, end) in SCRIPT_RANGES.items():
        if start <= cp <= end:
            return name
    return "other"


def get_script_name(language: str | None) -> str:
    script = get_script(language)
    return script.capitalize()


def get_native_name(language: str | None) -> str:
    return get_language_info(language)["native_name"]


def get_language_name(language: str | None) -> str:
    return get_language_info(language)["name"]


def get_response_language_name(language: str | None, base_language: str | None = None) -> str:
    """Human readable instruction for the LLM about the response language."""
    lang = normalize_language_code(language)
    base = normalize_language_code(base_language) if base_language else None
    if lang == "mixed":
        base_info = SUPPORTED_LANGUAGES.get(base or "en", SUPPORTED_LANGUAGES["en"])
        if base and base != "en":
            return (
                f"{base_info['gemini_name']} written in the same natural code-mixed style as the "
                f"question (native {base_info['name']} script mixed with common English fee terms)."
            )
        return "English, optionally with common words from the user's language."
    info = SUPPORTED_LANGUAGES.get(lang, SUPPORTED_LANGUAGES["en"])
    return f"{info['gemini_name']} ({info['name']})"


def supported_language_list() -> list[dict[str, Any]]:
    return [dict(v) for v in SUPPORTED_LANGUAGES.values()]


def base_language_of(language: str | None, base_language: str | None = None) -> str:
    """Resolve the language used for response templates (mixed -> its base)."""
    lang = normalize_language_code(language)
    if lang == "mixed":
        base = normalize_language_code(base_language, default="en")
        return base if base in SUPPORTED_LANGUAGES else "en"
    return lang if lang in SUPPORTED_LANGUAGES else "en"
