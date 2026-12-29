"""Multilingual NLP facade: detect -> normalize -> tokenize -> translate/transliterate."""
from __future__ import annotations

from typing import Any

from multilingual.language_detector import detect_language
from multilingual.language_mapper import (
    base_language_of, get_language_info, get_response_language_name, supported_language_list,
)
from multilingual.text_normalizer import normalize_text
from multilingual.tokenizer import extract_entities, token_statistics, tokenize
from multilingual.translation import translate_query_terms, translate_terms
from multilingual.transliteration import romanize, transliterate, transliterate_roman_to_native

__all__ = [
    "detect_language", "normalize_text", "tokenize", "extract_entities", "token_statistics",
    "translate_query_terms", "translate_terms", "romanize", "transliterate",
    "transliterate_roman_to_native", "base_language_of", "get_language_info",
    "get_response_language_name", "supported_language_list", "process_query", "MultilingualProcessor",
]


class MultilingualProcessor:
    """Runs the full multilingual pre-processing pipeline for a query.

    Preserves entities (roll numbers, amounts, academic years, codes, dates) and
    builds an English 'hint' used only for embedding/retrieval - the response is
    still produced in the user's language.
    """

    def process(self, text: str) -> dict[str, Any]:
        normalized_info = normalize_text(text, for_query=True)
        normalized = normalized_info["normalized"]
        detection = detect_language(normalized)
        base = base_language_of(detection["language"], detection.get("base_language"))
        tokens = tokenize(normalized, normalize=False)
        entities = extract_entities(tokens)
        stats = token_statistics(normalized, normalize=False)
        hint_info = translate_query_terms(normalized, base)
        romanized_info = romanize(normalized)
        literal_transliteration = transliterate_roman_to_native(normalized, base) if base != "en" else {
            "text": normalized, "transliterated": 0, "method": "none_needed"
        }

        data = {
            "original": text,
            "normalized": normalized,
            "normalization_changes": normalized_info["changes"],
            "detection": detection,
            "language": detection["language"],
            "base_language": base,
            "is_code_mixed": detection["is_code_mixed"],
            "confidence": detection["confidence"],
            "tokens": [t["text"] for t in tokens],
            "token_details": tokens,
            "entities": entities,
            "token_stats": {k: v for k, v in stats.items() if k != "tokens"},
            "english_hint": hint_info["english_hint"],
            "translation": hint_info,
            "romanized": romanized_info["romanized"],
            "native_transliteration": {
                "text": literal_transliteration["text"],
                "transliterated_terms": literal_transliteration.get("transliterated", 0),
                "method": literal_transliteration["method"],
            },
            "limitations": [
                "Romanized code-mixed detection uses a curated lexicon; uncommon spellings may default to English.",
                "Offline translation is term-level only; full translation uses Gemini when configured.",
            ],
        }
        return data

    def detect(self, text: str) -> dict[str, Any]:
        return detect_language(normalize_text(text)["normalized"])


_DEFAULT_PROCESSOR = MultilingualProcessor()


def process_query(text: str) -> dict[str, Any]:
    """Convenience wrapper around the default processor."""
    return _DEFAULT_PROCESSOR.process(text)
