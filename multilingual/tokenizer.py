"""Multilingual, entity-preserving tokenizer.

A transparent rule-based tokenizer that works across Latin, Telugu, Devanagari
(Hindi) and Tamil scripts without downloading language-specific tokenizers.

Entity types preserved as single tokens (never split):
  CURRENCY  currency amounts like "Rs. 45,000", "Rs 1,25,000.00", "5000"
            together with their symbol (marks plain "5000" as NUMBER)
  ROLL      long numeric identifiers (7-12 digits, e.g. 2300030001)
  YEAR      academic years e.g. "2026-2027", "2026-27"
  DATE      dd-mm-yyyy / dd/mm/yyyy
  CODE      department / course codes e.g. CSE, ECE, CS202, PHY101
  PERCENT   percentage values e.g. 10%
  NUMBER    plain numbers / decimals
  WORD      alphabetic tokens in any supported script (+ combining marks)
  PUNCT     punctuation marks
"""
from __future__ import annotations

import re
from typing import Any

from multilingual.text_normalizer import normalize_query

_LETTER = (
    r"A-Za-z\u00C0-\u024F"
    r"\u0900-\u097F"  # Devanagari
    r"\u0980-\u09FF"  # Bengali
    r"\u0B80-\u0BFF"  # Tamil
    r"\u0C00-\u0C7F"  # Telugu
    r"\u0C80-\u0CFF"  # Kannada
    r"\u0D00-\u0D7F"  # Malayalam
)
# Combining vowel signs / virama (so they stay glued to the base letter)
_COMBINING = r"\u0900-\u0903\u093A-\u094F\u0951-\u0957\u0962-\u0963\u0981-\u0983\u09BC\u09BE-\u09CD\u0B82\u0BBE-\u0BCD\u0BCA-\u0CCD\u0C00-\u0C04\u0C3E-\u0C56\u0C62-\u0C63\u0C81-\u0C83\u0CBC\u0CBE-\u0CCD\u0CCA-\u0CD6\u0CE2-\u0CE3\u0D00-\u0D03\u0D3B-\u0D4D\u0D62-\u0D63"
_LETTER_CLASS = rf"[{_LETTER}][{_LETTER}{_COMBINING}]*"

# Order matters: more specific patterns first.
TOKEN_SPEC: list[tuple[str, re.Pattern[str]]] = [
    ("CURRENCY", re.compile(r"(?:Rs\.?|₹|INR)\s?\d[\d,]*(?:\.\d+)?", re.IGNORECASE)),
    ("DATE", re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b")),
    ("YEAR", re.compile(r"\b(?:19|20)\d{2}\s?[-/]\s?(?:(?:19|20)?\d{2}|\d{2})\b")),
    ("YEAR_RANGE", re.compile(r"\b(?:19|20)\d{2}\s?(?:to|-)\s?(?:19|20)\d{2}\b", re.IGNORECASE)),
    ("ROLL", re.compile(r"\b\d{7,12}\b")),
    ("PERCENT", re.compile(r"\b\d+(?:\.\d+)?\s?%")),
    ("CODE", re.compile(r"\b[A-Za-z]{2,6}\d{1,4}[A-Za-z]?\b")),
    ("NUMBER", re.compile(r"\b\d+(?:[.,]\d+)*\b")),
    ("PUNCT", re.compile(r"[.,;:!?()\[\]{}\"'/\\|@#$%^&*_+=<>~`₹–—]")),
    ("WORD", re.compile(_LETTER_CLASS)),
]

_MASTER_PATTERN = re.compile("|".join(f"(?P<{name}>{pattern.pattern})" for name, pattern in TOKEN_SPEC))

# Department / degree codes that are pure uppercase letters (CSE, ECE, IT, MBA...)
_KNOWN_CODES = {
    "CSE", "ECE", "EEE", "ME", "MECH", "CIVIL", "IT", "AIML", "AI", "DS", "CSD", "IOT", "MBA", "BBA",
    "BCA", "MCA", "BSC", "MSC", "BTECH", "MTECH", "PHD", "HOSTEL", "EXAM", "FEE", "FEES", "SEM",
    "UG", "PG", "NSS", "NCC", "ECE", "CS", "CSE", "AIDS", "VLSI", "CAD", "CAM",
}

_MULTI_PUNCT = {"...", "?!", "!!", "??"}


def _classify_word(text: str) -> str:
    stripped = text.strip(".")
    # Uppercase pure-ASCII 2-6 letter word that looks like a department code.
    if stripped.isascii() and stripped.isupper() and 2 <= len(stripped) <= 6 and stripped.isalpha():
        return "CODE"
    return "WORD"


def tokenize(text: str, *, normalize: bool = True) -> list[dict[str, Any]]:
    """Tokenize multilingual text into typed tokens.

    Returns a list of {"index", "text", "type", "start", "end", "lower"} dicts.
    """
    source = normalize_query(text) if normalize else (text or "")
    tokens: list[dict[str, Any]] = []
    pos = 0
    index = 0
    length = len(source)
    while pos < length:
        ch = source[pos]
        if ch.isspace():
            pos += 1
            continue
        match = _MASTER_PATTERN.match(source, pos)
        if not match:
            # Unknown symbol: keep as its own token so nothing is lost.
            tokens.append({"index": index, "text": ch, "type": "OTHER", "start": pos, "end": pos + 1, "lower": ch.lower()})
            index += 1
            pos += 1
            continue
        kind = match.lastgroup or "OTHER"
        value = match.group(0)
        span_start, span_end = match.start(), match.end()
        # Merge repeated punctuation like "??" or "!!" into one token.
        if kind == "PUNCT" and value in "!?":
            while span_end < length and source[span_end] == value:
                span_end += 1
            value = source[span_start:span_end]
        if kind in ("WORD", "YEAR_RANGE"):
            kind = _classify_word(value) if kind == "WORD" else "YEAR"
        tokens.append({
            "index": index, "text": value, "type": kind,
            "start": span_start, "end": span_end, "lower": value.lower(),
        })
        index += 1
        pos = span_end
    return tokens


def token_texts(text: str, *, normalize: bool = True) -> list[str]:
    return [t["text"] for t in tokenize(text, normalize=normalize)]


def token_type_map(text: str) -> list[tuple[str, str]]:
    return [(t["text"], t["type"]) for t in tokenize(text)]


def extract_entities(tokens: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Group tokens by entity type, preserving order and de-duplicating exact repeats."""
    grouped: dict[str, list[str]] = {}
    for token in tokens:
        if token["type"] in ("WORD", "PUNCT", "OTHER"):
            continue
        bucket = grouped.setdefault(token["type"].lower(), [])
        if token["text"] not in bucket:
            bucket.append(token["text"])
    return grouped


def token_statistics(text: str, *, normalize: bool = True) -> dict[str, Any]:
    tokens = tokenize(text, normalize=normalize)
    counts: dict[str, int] = {}
    for token in tokens:
        counts[token["type"]] = counts.get(token["type"], 0) + 1
    non_ws = len(re.sub(r"\s+", "", text or ""))
    return {
        "token_count": len(tokens),
        "char_count": len(text or ""),
        "non_whitespace_chars": non_ws,
        "type_counts": counts,
        "word_count": sum(1 for t in tokens if t["type"] == "WORD"),
        "entity_count": sum(v for k, v in counts.items() if k not in ("WORD", "PUNCT", "OTHER")),
        "tokens": [t["text"] for t in tokens],
    }


def entities_for_chunking(text: str) -> list[str]:
    tokens = tokenize(text)
    return [t["text"] for t in tokens if t["type"] in ("CURRENCY", "ROLL", "YEAR", "DATE", "CODE", "NUMBER", "PERCENT")]


def estimate_subword_tokens(text: str) -> int:
    """Cheap sub-word estimate used for chunk metadata (no model needed).

    Multilingual tokenizers typically produce ~1.2-2 tokens per whitespace word
    for Latin text and more fragments for Indic scripts. We count word-like
    tokens and punctuation with a conservative multiplier.
    """
    tokens = tokenize(text, normalize=False)
    total = 0
    for token in tokens:
        kind = token["type"]
        if kind in ("CURRENCY", "DATE", "YEAR", "ROLL", "CODE", "NUMBER", "PERCENT"):
            total += 3
        elif kind == "WORD":
            word = token["text"]
            if word.isascii():
                total += max(1, round(len(word) / 4.2))
            else:
                # Indic grapheme clusters are often split into 2-4 byte-level tokens.
                total += max(2, round(len(word) / 2.2))
        else:
            total += 1
    return total


__all__ = [
    "tokenize", "token_texts", "token_type_map", "extract_entities", "token_statistics",
    "estimate_subword_tokens", "entities_for_chunking", "TOKEN_SPEC",
]
