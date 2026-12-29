"""Multilingual NLP: language detection, code-mixed handling, normalisation, translation hints, transliteration.

Detection cases are taken from the labelled evaluation dataset so the tests and the
evaluation report measure the same thing.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from multilingual import process_query
from multilingual.language_detector import detect_language
from multilingual.text_normalizer import normalize_text
from multilingual.transliteration import romanize

DATASET = json.loads((Path(__file__).resolve().parents[1] / "data" / "evaluation" / "eval_dataset.json").read_text(encoding="utf-8"))
DETECTION = DATASET["language_detection"]


def _cases(language: str):
    return [pytest.param(item["text"], item["base_language"], id=item["text"][:30]) for item in DETECTION if item["language"] == language]


@pytest.mark.parametrize("text,base", _cases("en"))
def test_english_detection(text, base):
    r = process_query(text)
    assert (r["language"], r["base_language"]) == ("en", "en")


@pytest.mark.parametrize("text,base", _cases("te"))
def test_telugu_detection(text, base):
    r = process_query(text)
    assert (r["language"], r["base_language"]) == ("te", "te")
    assert r["detection"]["script"].lower().startswith("telugu")


@pytest.mark.parametrize("text,base", _cases("hi"))
def test_hindi_detection(text, base):
    r = process_query(text)
    assert (r["language"], r["base_language"]) == ("hi", "hi")


@pytest.mark.parametrize("text,base", _cases("ta"))
def test_tamil_detection(text, base):
    r = process_query(text)
    assert (r["language"], r["base_language"]) == ("ta", "ta")


@pytest.mark.parametrize("text,base", _cases("mixed"))
def test_code_mixed_detection_identifies_base_language(text, base):
    r = process_query(text)
    assert r["language"] == "mixed"
    assert r["is_code_mixed"] is True
    assert r["base_language"] == base


def test_code_mixed_queries_get_english_retrieval_hint():
    hints = {q: process_query(q)["english_hint"].lower() for q in
             ("Hostel fee details cheppu.", "Total fees kitna hai?", "Tuition fee evlo?", "CSE fee entha?")}
    assert all("how much" in h or "tell" in h for h in hints.values()), hints
    assert "cse" in hints["CSE fee entha?"]  # department code kept


def test_native_script_queries_get_english_hint_for_retrieval():
    assert "hostel" in process_query("హాస్టల్ ఫీజు ఎంత?")["english_hint"].lower()
    assert "fee" in process_query("हॉस्टल फीस कितनी है?")["english_hint"].lower()
    assert "fee" in process_query("விடுதி கட்டணம் எவ்வளவு?")["english_hint"].lower()


def test_detection_confidence_is_a_probability():
    for item in DETECTION[:15]:
        c = detect_language(item["text"])["confidence"]
        assert 0.0 <= c <= 1.0


def test_empty_and_numeric_only_input_do_not_crash():
    assert process_query("   ")["language"] in ("en", "unknown", "mixed")
    r = process_query("2300030001")
    assert r["entities"]["roll"] == ["2300030001"]


def test_normalizer_converts_native_digits_and_strips_invisible_characters():
    out = normalize_text("फीस २०२६ \u200b ఫీజు ౩౦,౦౦౦   ")
    assert "2026" in out["normalized"]
    assert "30,000" in out["normalized"]
    assert "\u200b" not in out["normalized"]
    assert out["normalized"] == out["normalized"].strip()
    assert "  " not in out["normalized"]


def test_normalizer_keeps_currency_amounts_and_years():
    out = normalize_text("Tuition ₹1,06,000 for 2026-2027 semester 3")["normalized"]
    for piece in ("1,06,000", "2026-2027", "3"):
        assert piece in out


def test_romanization_of_native_scripts():
    assert romanize("హాస్టల్")["romanized"].strip()
    assert romanize("फीस")["romanized"].isascii()
    assert romanize("கட்டணம்")["romanized"].isascii()


def test_response_language_follows_query_base_language():
    assert process_query("नमस्ते, मेरी फीस कितनी बाकी है?")["base_language"] == "hi"
    assert process_query("naa fee entha baaki undi?")["base_language"] == "te"


# --- regressions from held-out evaluation v1 -------------------------------------------
@pytest.mark.parametrize("text,base", [
    ("caution deposit thirumba kidaikuma?", "ta"),
    ("cheque tho pay cheyyocha?", "te"),
    ("fees online pay kar sakte hain?", "hi"),
])
def test_romanized_ability_and_refund_words_are_code_mixed(text, base):
    r = process_query(text)
    assert (r["language"], r["base_language"]) == ("mixed", base)


def test_native_stems_with_case_endings_are_translated():
    assert "late" in process_query("தாமதக் கட்டணம் ஒரு நாளுக்கு எவ்வளவு?")["english_hint"]
    assert "per day" in process_query("தாமதக் கட்டணம் ஒரு நாளுக்கு எவ்வளவு?")["english_hint"]
    hint = process_query("క్యాషన్ డిపాజిట్ తిరిగి ఇస్తారా?")["english_hint"]
    assert "caution" in hint and "deposit" in hint and "refund" in hint
    assert "cheque" in process_query("क्या चेक से फीस भुगतान कर सकते हैं?")["english_hint"]


def test_payment_method_questions_are_policy_not_records():
    from backend.services.response_service import detect_intents

    for q in ("क्या चेक से फीस भुगतान कर सकते हैं?", "Can I pay my fees by demand draft?", "cheque tho pay cheyyocha?"):
        intents = detect_intents(q, process_query(q), None)
        assert intents["docs"] is True and intents["paid"] is False, q
    pending = detect_intents("How much fee is pending?", process_query("How much fee is pending?"), None)
    assert pending["records"] is True


def test_exam_subtype_fees_are_policy_but_own_exam_fee_is_records():
    from backend.services.response_service import detect_intents

    for q in ("What is the supplementary examination fee?", "backlog fee per paper?", "supplementary exam fee kitni lagegi?"):
        intents = detect_intents(q, process_query(q), None)
        assert intents["docs"] is True and intents["records"] is False, q
    own = detect_intents("What is my exam fee?", process_query("What is my exam fee?"), None)
    assert own["records"] is True
