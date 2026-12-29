"""Entity-preserving multilingual tokenisation."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from multilingual import process_query
from multilingual.tokenizer import extract_entities, token_statistics, tokenize

DATASET = json.loads((Path(__file__).resolve().parents[1] / "data" / "evaluation" / "eval_dataset.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("item", DATASET["entity_preservation"], ids=lambda i: i["text"][:30])
def test_entities_survive_normalisation_and_tokenisation(item):
    r = process_query(item["text"])
    blob = r["normalized"] + " " + " ".join(r["tokens"])
    for entity in item["must_keep"]:
        assert entity in blob, (entity, r["tokens"])


def test_roll_number_amount_and_date_are_single_typed_tokens():
    tokens = tokenize("Roll 2300030001 paid Rs. 20,000 on 12/08/2026")
    by_text = {t["text"]: t["type"].lower() for t in tokens}
    assert by_text.get("2300030001") == "roll"
    assert any(t["type"].lower() == "currency" and "20,000" in t["text"] for t in tokens)
    assert by_text.get("12/08/2026") == "date"


def test_parent_login_id_keeps_roll_number():
    entities = extract_entities(tokenize("parent@2300030002 hostel fee"))
    assert "2300030002" in " ".join(sum(entities.values(), []))


def test_department_code_and_academic_year_detected():
    entities = extract_entities(tokenize("CSE fee for 2026-2027"))
    flat = " ".join(sum(entities.values(), []))
    assert "CSE" in flat and "2026-2027" in flat


def test_indic_words_are_not_split_inside_a_word():
    tokens = [t["text"] for t in tokenize("హాస్టల్ ఫీజు ఎంత")]
    assert tokens[:3] == ["హాస్టల్", "ఫీజు", "ఎంత"]
    tokens = [t["text"] for t in tokenize("என் குழந்தையின் கட்டணம்")]
    assert "குழந்தையின்" in tokens


def test_token_statistics_counts_match_tokens():
    stats = token_statistics("Hostel fee ₹30,000 for CSE 2026-2027")
    assert stats["tokens"], stats
    assert stats["token_count"] == len(stats["tokens"])
