"""Text normalization that preserves fee-related entities.

Normalization steps (in order):
  1. Unicode NFC
  2. Remove invisible / control characters (zero-width space, BOM, soft hyphen, ...)
  3. Normalize typographic quotes / dashes / bullets to ASCII equivalents
  4. Convert native digits (Telugu, Devanagari, Tamil, Arabic-Indic) to ASCII digits
     so numeric entities survive downstream processing
  5. Repair common OCR / PDF artefacts ("Rs . 500" -> "Rs. 500", spaced commas)
  6. Collapse whitespace (single spaces, no newlines)

The original text is always returned alongside the normalized text so that no
information (roll numbers, currency values, dates, department codes, ...) is lost.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

# Zero-width / format characters to drop
_INVISIBLE_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad\u180e]")
# Control chars except \n and \t
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_QUOTE_MAP = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2032": "'", "\u2033": '"',
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": " - ", "\u2212": "-",
    "\u00a0": " ", "\u2007": " ", "\u202f": " ", "\u3000": " ",
    "\u2022": "-", "\u00b7": "-", "\u2026": "...",
    "\u0964": ".", "\u0965": ".",  # Devanagari danda
    "\u0c64": ".",  # Telugu double danda (rare)
}

_NATIVE_DIGIT_ZEROS = [0x0660, 0x06F0, 0x0966, 0x09E6, 0x0BE6, 0x0C66, 0x0CE6, 0x0D66]


def _convert_digits(text: str) -> tuple[str, int]:
    out: list[str] = []
    changed = 0
    for ch in text:
        cp = ord(ch)
        replaced = False
        for zero in _NATIVE_DIGIT_ZEROS:
            if zero <= cp <= zero + 9:
                out.append(chr(ord("0") + (cp - zero)))
                changed += 1
                replaced = True
                break
        if not replaced:
            out.append(ch)
    return "".join(out), changed


def normalize_unicode(text: str) -> str:
    return unicodedata.normalize("NFC", text or "")


def normalize_text(text: str, *, for_query: bool = True) -> dict[str, Any]:
    """Normalize text and report what changed.

    Returns {"original", "normalized", "changes": [str, ...], "digits_converted": int}.
    """
    original = text or ""
    changes: list[str] = []
    current = normalize_unicode(original)
    if current != original:
        changes.append("unicode_nfc")

    after_invisible = _INVISIBLE_RE.sub("", current)
    if after_invisible != current:
        changes.append("removed_invisible_characters")
    current = after_invisible

    after_control = _CONTROL_RE.sub(" ", current)
    if after_control != current:
        changes.append("removed_control_characters")
    current = after_control

    replaced_quotes = "".join(_QUOTE_MAP.get(ch, ch) for ch in current)
    if replaced_quotes != current:
        changes.append("normalized_punctuation")
    current = replaced_quotes

    # OCR / PDF artefacts (only obvious patterns, never touching real numbers)
    before_ocr = current
    current = re.sub(r"\bRs\s*\.\s*", "Rs. ", current)
    current = re.sub(r"\bRs\.\s+(?=\d)", "Rs. ", current)
    current = re.sub(r"\bINR\s+(?=\d)", "Rs. ", current)
    current = re.sub(r"\bRs\s+(?=\d)", "Rs. ", current)
    current = re.sub(r"(?<=\d)\s*,\s*(?=\d{2,3}\b)", ",", current)
    current = re.sub(r"(\d)\s*\.\s*(\d)", r"\1.\2", current)
    current = re.sub(r"[ \t]+([,.;:!?%)])", r"\1", current)
    current = re.sub(r"([(])\s+", r"\1", current)
    current = re.sub(r"(?<=\d)%", "%", current)
    if current != before_ocr:
        changes.append("repaired_ocr_artifacts")

    digits_text, digit_count = _convert_digits(current)
    if digit_count:
        changes.append("converted_native_digits_to_ascii")
    current = digits_text

    # Whitespace collapsing (also removes newlines; for documents use rag text cleaner)
    before_ws = current
    current = re.sub(r"[ \t\r\f\v]+", " ", current)
    current = re.sub(r"\s*\n\s*", " " if for_query else "\n", current)
    current = re.sub(r" {2,}", " ", current).strip()
    if current != before_ws:
        changes.append("collapsed_whitespace")

    return {
        "original": original,
        "normalized": current,
        "changes": changes,
        "digits_converted": digit_count,
    }


def normalize_query(text: str) -> str:
    """Convenience: return just the normalized query string."""
    return normalize_text(text, for_query=True)["normalized"]


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\u00a0", " ")).strip()


__all__ = ["normalize_text", "normalize_query", "normalize_unicode", "normalize_whitespace"]
