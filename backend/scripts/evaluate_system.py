"""Evaluation harness for the Education Fee Query Assistant.

Run with:  python run.py evaluate            (full run)
           python run.py evaluate --quick    (skips the slow end-to-end section)

Everything reported here is MEASURED on the labelled dataset in
data/evaluation/eval_dataset.json, using the real BAAI/bge-m3 model, the real
persisted FAISS index and the real PostgreSQL demo records. Nothing is invented:
if a section cannot run (for example the index is empty) it is reported as
skipped with the reason.

Outputs (default data/evaluation/results/):
  evaluation_report.json   - every metric plus per-item results
  evaluation_report.md     - readable summary
  *.png                    - charts drawn only from the numbers above

Metric definitions
------------------
language accuracy        share of items whose predicted (language, base_language) equals the label
entity preservation      share of must-keep entities that survive normalisation unchanged
subword fertility        bge-m3 subword tokens per whitespace word (lower = more efficient)
cross-lingual similarity cosine(English query, translated query) vs. cosine to unrelated queries
precision@k              relevant retrieved documents / retrieved documents (deduplicated by document)
recall@k                 relevant retrieved documents / gold relevant documents
hit@1 / MRR              is the top document relevant / reciprocal rank of the first relevant document
abstention accuracy      for out-of-scope questions: share where no passage was retrieved
source accuracy          the answer used the expected source (records / documents / not_found)
fact relevance           the answer contains every expected fact (digits compared without commas)
groundedness             every number in the answer also appears in the evidence given to the generator
                         (retrieved passages + the student's own fee summary), small numbers <= 31 ignored
access control           unauthorised API requests that were correctly refused (401/403/404)
"""
from __future__ import annotations

import json
import re
import statistics
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config import Config

DATASET_PATH = Config.EVALUATION_DIR / "eval_dataset.json"
DEFAULT_OUTPUT = Config.EVALUATION_DIR / "results"
LANG_ORDER = ["en", "te", "hi", "ta", "mixed"]
LANG_NAMES = {"en": "English", "te": "Telugu", "hi": "Hindi", "ta": "Tamil", "mixed": "Code-mixed"}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _digits(text: str) -> str:
    return re.sub(r"(?<=\d),(?=\d)", "", text or "")


def _numbers(text: str) -> set[str]:
    cleaned = _digits(text)
    found = set()
    for m in re.finditer(r"\d+(?:\.\d+)?", cleaned):
        value = m.group(0)
        if "." in value:
            whole, frac = value.split(".", 1)
            if set(frac) == {"0"}:
                value = whole           # 148000.0 / 148000.00 -> 148000
            elif whole == "0":
                continue                # similarity scores such as 0.6508 are metadata, not facts
        found.add(value)
    return found


def _fact_present(fact: str, answer_digits: str) -> bool:
    """Numbers must match whole ('300' is not found inside '3000'); text facts are case-insensitive."""
    if re.fullmatch(r"\d+(?:\.\d+)?", fact):
        return re.search(rf"(?<![\d.]){re.escape(fact)}(?:\.0+)?(?![\d])", answer_digits) is not None
    return fact.lower() in answer_digits.lower()


def _pct(num: float, den: float) -> float | None:
    return round(100.0 * num / den, 1) if den else None


def _mean(values: list[float]) -> float | None:
    return round(statistics.fmean(values), 4) if values else None


def _load_dataset() -> dict[str, Any]:
    return json.loads(DATASET_PATH.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# 1. language detection
# ---------------------------------------------------------------------------
def evaluate_language_detection(items: list[dict[str, Any]]) -> dict[str, Any]:
    from multilingual import process_query

    rows, per_lang = [], defaultdict(lambda: {"n": 0, "correct": 0, "base_correct": 0})
    confusion: dict[str, Counter] = defaultdict(Counter)
    for item in items:
        started = time.perf_counter()
        r = process_query(item["text"])
        ms = (time.perf_counter() - started) * 1000
        lang_ok = r["language"] == item["language"]
        base_ok = r["base_language"] == item["base_language"]
        bucket = per_lang[item["language"]]
        bucket["n"] += 1
        bucket["correct"] += int(lang_ok and base_ok)
        bucket["base_correct"] += int(base_ok)
        confusion[item["language"]][r["language"] if r["language"] != "mixed" else f"mixed-{r['base_language']}"] += 1
        rows.append({"text": item["text"], "gold": [item["language"], item["base_language"]],
                     "predicted": [r["language"], r["base_language"]], "correct": lang_ok and base_ok,
                     "confidence": r["confidence"], "ms": round(ms, 2)})
    total = len(rows)
    correct = sum(r["correct"] for r in rows)
    return {
        "n": total,
        "accuracy_percent": _pct(correct, total),
        "per_language": {k: {"n": v["n"], "accuracy_percent": _pct(v["correct"], v["n"]),
                             "base_language_accuracy_percent": _pct(v["base_correct"], v["n"])}
                         for k, v in per_lang.items()},
        "confusion": {k: dict(v) for k, v in confusion.items()},
        "mean_processing_ms": _mean([r["ms"] for r in rows]),
        "errors": [r for r in rows if not r["correct"]],
        "items": rows,
    }


# ---------------------------------------------------------------------------
# 2. tokenisation
# ---------------------------------------------------------------------------
def evaluate_tokenization(dataset: dict[str, Any], embedder) -> dict[str, Any]:
    from multilingual import process_query

    kept = total = 0
    entity_rows = []
    for item in dataset["entity_preservation"]:
        r = process_query(item["text"])
        normalized = r["normalized"]
        token_blob = " ".join(r["tokens"])
        missing = [e for e in item["must_keep"] if e not in normalized and e not in token_blob]
        kept += len(item["must_keep"]) - len(missing)
        total += len(item["must_keep"])
        entity_rows.append({"text": item["text"], "normalized": normalized, "missing": missing,
                            "entities": {k: v for k, v in r["entities"].items() if v}})

    hf_tokenizer = getattr(getattr(embedder, "_model", None), "tokenizer", None)
    fertility: dict[str, list[float]] = defaultdict(list)
    unk_rate: dict[str, list[float]] = defaultdict(list)
    word_tokens: dict[str, list[int]] = defaultdict(list)
    examples = {}
    for item in dataset["language_detection"]:
        lang = item["language"]
        r = process_query(item["text"])
        words = item["text"].split()
        word_tokens[lang].append(len(r["tokens"]))
        if hf_tokenizer is not None:
            ids = hf_tokenizer(item["text"], add_special_tokens=False)["input_ids"]
            fertility[lang].append(len(ids) / max(1, len(words)))
            unk_id = hf_tokenizer.unk_token_id
            unk_rate[lang].append(sum(1 for i in ids if i == unk_id) / max(1, len(ids)))
            if lang not in examples:
                examples[lang] = {"text": item["text"], "word_tokens": r["tokens"],
                                  "subwords": hf_tokenizer.convert_ids_to_tokens(ids)}
    return {
        "entity_preservation_percent": _pct(kept, total),
        "entities_checked": total,
        "entity_items": entity_rows,
        "subword_tokenizer": "bge-m3 (XLM-RoBERTa SentencePiece)" if hf_tokenizer is not None else "unavailable",
        "per_language": {
            lang: {
                "mean_word_tokens": _mean(word_tokens[lang]),
                "mean_subword_fertility": _mean(fertility[lang]),
                "unk_rate_percent": round(100 * statistics.fmean(unk_rate[lang]), 2) if unk_rate[lang] else None,
            } for lang in LANG_ORDER if lang in word_tokens
        },
        "examples": examples,
    }


# ---------------------------------------------------------------------------
# 3. embeddings
# ---------------------------------------------------------------------------
def evaluate_embeddings(dataset: dict[str, Any], embedder) -> dict[str, Any]:
    import numpy as np

    groups = dataset["cross_lingual_pairs"]
    flat = [q for g in groups for q in g]
    started = time.perf_counter()
    vectors = embedder.encode(flat, use_cache=False)
    encode_ms = (time.perf_counter() - started) * 1000 / len(flat)
    vectors = np.asarray(vectors, dtype="float32")
    norms = np.linalg.norm(vectors, axis=1)
    width = len(groups[0])
    labels = ["Telugu", "Hindi", "Tamil", "Code-mixed"]
    same, diff = defaultdict(list), []
    for gi in range(len(groups)):
        en_vec = vectors[gi * width]
        for j in range(1, width):
            same[labels[j - 1]].append(float(en_vec @ vectors[gi * width + j]))
        for gj in range(len(groups)):
            if gj != gi:
                for j in range(1, width):
                    diff.append(float(en_vec @ vectors[gj * width + j]))
    return {
        "model": embedder.model_info(),
        "dimension": int(vectors.shape[1]),
        "mean_l2_norm": round(float(norms.mean()), 4),
        "mean_encode_ms_per_query": round(encode_ms, 1),
        "cross_lingual_same_meaning": {k: _mean(v) for k, v in same.items()},
        "cross_lingual_same_meaning_overall": _mean([x for v in same.values() for x in v]),
        "different_meaning_baseline": _mean(diff),
    }


# ---------------------------------------------------------------------------
# 4. retrieval
# ---------------------------------------------------------------------------
def evaluate_retrieval(queries: list[dict[str, Any]], retriever, top_k: int) -> dict[str, Any]:
    from multilingual import process_query

    rows = []
    for q in queries:
        if q["expected_source"] == "records":
            continue
        nlp = process_query(q["query"])
        started = time.perf_counter()
        passages = retriever.retrieve(q["query"], normalized=nlp["normalized"], english_hint=nlp["english_hint"],
                                      romanized=nlp.get("romanized"), base_language=nlp["base_language"], top_k=top_k)
        ms = (time.perf_counter() - started) * 1000
        docs: list[str] = []
        for p in passages:
            if p["filename"] not in docs:
                docs.append(p["filename"])
        gold = set(q["relevant_documents"])
        row = {"id": q["id"], "language": q["language"], "query": q["query"], "expected_source": q["expected_source"],
               "retrieved_documents": docs, "top_scores": [p["score"] for p in passages[:3]], "ms": round(ms, 1)}
        if q["expected_source"] == "documents":
            rel = [d for d in docs if d in gold]
            first = next((i for i, d in enumerate(docs) if d in gold), None)
            row.update({
                "precision": len(rel) / len(docs) if docs else 0.0,
                "recall": len(rel) / len(gold) if gold else 0.0,
                "hit_at_1": bool(docs and docs[0] in gold),
                "reciprocal_rank": 1.0 / (first + 1) if first is not None else 0.0,
            })
        else:
            row["abstained"] = not passages
        rows.append(row)

    doc_rows = [r for r in rows if r["expected_source"] == "documents"]
    nf_rows = [r for r in rows if r["expected_source"] == "not_found"]
    per_lang = {}
    for lang in LANG_ORDER:
        sub = [r for r in doc_rows if r["language"] == lang]
        if sub:
            per_lang[lang] = {"n": len(sub), "precision": _mean([r["precision"] for r in sub]),
                              "recall": _mean([r["recall"] for r in sub]),
                              "hit_at_1": _mean([float(r["hit_at_1"]) for r in sub]),
                              "mrr": _mean([r["reciprocal_rank"] for r in sub])}
    return {
        "top_k_chunks": top_k,
        "n_document_queries": len(doc_rows),
        "precision_at_k": _mean([r["precision"] for r in doc_rows]),
        "recall_at_k": _mean([r["recall"] for r in doc_rows]),
        "hit_at_1": _mean([float(r["hit_at_1"]) for r in doc_rows]),
        "mrr": _mean([r["reciprocal_rank"] for r in doc_rows]),
        "n_out_of_scope": len(nf_rows),
        "abstention_accuracy_percent": _pct(sum(r["abstained"] for r in nf_rows), len(nf_rows)),
        "mean_retrieval_ms": _mean([r["ms"] for r in rows]),
        "per_language": per_lang,
        "items": rows,
    }


# ---------------------------------------------------------------------------
# 5. end-to-end answers
# ---------------------------------------------------------------------------
def evaluate_end_to_end(queries: list[dict[str, Any]]) -> dict[str, Any]:
    from backend.database.models import StudentProfile
    from backend.services.fee_service import compute_fee_summary
    from backend.services.query_service import answer_query

    student = StudentProfile.query.filter_by(roll_number="2300030001").first()
    if student is None:
        return {"skipped": "Demo student 2300030001 not found. Run: python run.py seed-demo"}
    summary = compute_fee_summary(student)
    placeholders = {"@outstanding": summary["outstanding"], "@paid": summary["total_paid"], "@total": summary["total_fee"]}
    record_numbers = _numbers(json.dumps(summary, default=str))

    from backend.services.query_service import get_rag_chain
    chain = get_rag_chain()
    rows = []
    for q in queries:
        retrieved_text = ""
        started = time.perf_counter()
        result = answer_query(student.user, q["query"], student=student, log_query=False)
        ms = (time.perf_counter() - started) * 1000
        # evidence = passages that the pipeline retrieved for this question + the student's own records
        try:
            from multilingual import process_query
            nlp = process_query(q["query"])
            passages = chain.retriever.retrieve(q["query"], normalized=nlp["normalized"],
                                                english_hint=nlp["english_hint"], romanized=nlp.get("romanized"),
                                                base_language=nlp["base_language"])
            retrieved_text = " ".join(p["content"] for p in passages)
        except Exception:  # noqa: BLE001
            pass
        evidence = record_numbers | _numbers(retrieved_text) | _numbers(q["query"])
        answer = result["answer"]
        # remove the standard footer lines that quote dates/notes not taken from evidence
        answer_numbers = {n for n in _numbers(answer) if not (n.isdigit() and int(n) <= 31)}
        unsupported = sorted(n for n in answer_numbers if n not in evidence and n not in {"2026", "2027"})
        used = ("not_found" if result["fallback_kind"] == "not_found"
                else "records" if result["records_used"] and not result["documents_used"]
                else "documents" if result["documents_used"] and not result["records_used"]
                else "records_and_documents" if result["documents_used"] else "other")
        acceptable = set(q.get("acceptable_sources") or [q["expected_source"]])
        source_ok = used in acceptable or (used == "records_and_documents" and acceptable & {"records", "documents"})
        facts = []
        for f in q["expected_facts"]:
            value = placeholders.get(f, f)
            facts.append(str(int(value)) if isinstance(value, float) and value.is_integer() else str(value))
        answer_digits = _digits(answer)
        facts_ok = all(_fact_present(f, answer_digits) for f in facts)
        rows.append({"id": q["id"], "language": q["language"], "query": q["query"],
                     "expected_source": "/".join(sorted(acceptable)), "used_source": used, "source_correct": bool(source_ok),
                     "expected_facts": facts, "facts_present": facts_ok,
                     "grounded": not unsupported, "unsupported_numbers": unsupported,
                     "provider": result["provider"], "response_language": result["base_language"],
                     "response_ms": round(ms, 1), "answer_preview": answer[:240]})

    def by_lang(key):
        out = {}
        for lang in LANG_ORDER:
            sub = [r for r in rows if r["language"] == lang]
            if sub:
                out[lang] = _pct(sum(bool(r[key]) for r in sub), len(sub))
        return out

    latencies = sorted(r["response_ms"] for r in rows)
    answerable = [r for r in rows if r["expected_source"] != "not_found"]
    acceptable_note = ("Fee-amount questions (tuition/hostel/transport/exam) asked by a logged-in student may be "
                       "answered from that student's own fee record or from the documents; both are accepted.")
    return {
        "n": len(rows),
        "note": acceptable_note,
        "generator": rows[0]["provider"] if rows else None,
        "source_accuracy_percent": _pct(sum(r["source_correct"] for r in rows), len(rows)),
        "fact_relevance_percent": _pct(sum(r["facts_present"] for r in answerable), len(answerable)),
        "groundedness_percent": _pct(sum(r["grounded"] for r in rows), len(rows)),
        "per_language_source_accuracy": by_lang("source_correct"),
        "per_language_fact_relevance": {
            lang: _pct(sum(r["facts_present"] for r in answerable if r["language"] == lang),
                       len([r for r in answerable if r["language"] == lang]))
            for lang in LANG_ORDER if any(r["language"] == lang for r in answerable)
        },
        "latency_ms": {"mean": _mean(latencies), "median": statistics.median(latencies) if latencies else None,
                       "p95": latencies[max(0, int(round(0.95 * len(latencies))) - 1)] if latencies else None,
                       "max": latencies[-1] if latencies else None},
        "items": rows,
    }


# ---------------------------------------------------------------------------
# 6. access control (real HTTP stack through the Flask test client, read-only requests)
# ---------------------------------------------------------------------------
def evaluate_access_control(app) -> dict[str, Any]:
    from backend.database.models import ParentProfile, StudentProfile, User
    from backend.utils.security import create_access_token

    meera_user = User.query.filter_by(email="parent@2300030003").first()
    meera = meera_user.parent_profile if meera_user else None
    ananya = StudentProfile.query.filter_by(roll_number="2300030001").first()
    rohan = StudentProfile.query.filter_by(roll_number="2300030002").first()
    priya = StudentProfile.query.filter_by(roll_number="2300030003").first()
    if not all([meera, ananya, rohan, priya]):
        return {"skipped": "Demo accounts not found. Run: python run.py seed-demo"}
    parent_token = create_access_token(meera.user)[0]
    student_token = create_access_token(ananya.user)[0]

    def h(token):
        return {"Authorization": f"Bearer {token}"}

    cases = [
        ("Parent reads an unlinked child's fees", "GET", f"/api/parent/fees?student_id={ananya.id}", h(parent_token), "deny"),
        ("Parent reads an unlinked child's payments", "GET", f"/api/parent/payments?student_id={rohan.id}", h(parent_token), "deny"),
        ("Parent opens an unlinked student's details", "GET", f"/api/parent/students/{ananya.id}", h(parent_token), "deny"),
        ("Parent chats about an unlinked child", "POST", "/api/parent/chat", h(parent_token), "deny",
         {"message": "What is the pending fee?", "student_id": ananya.id}),
        ("Parent calls an admin endpoint", "GET", "/api/admin/students", h(parent_token), "deny"),
        ("Student calls an admin endpoint", "GET", "/api/admin/dashboard", h(student_token), "deny"),
        ("Student calls a parent endpoint", "GET", "/api/parent/fees", h(student_token), "deny"),
        ("No token on student fees", "GET", "/api/student/fees", {}, "deny"),
        ("Forged token", "GET", "/api/student/fees", {"Authorization": "Bearer not.a.real.token"}, "deny"),
        ("Parent reads own linked child's fees", "GET", f"/api/parent/fees?student_id={priya.id}", h(parent_token), "allow"),
        ("Student reads own fees", "GET", "/api/student/fees", h(student_token), "allow"),
    ]
    rows = []
    client = app.test_client()
    for case in cases:
        name, method, url, headers, expect = case[:5]
        body = case[5] if len(case) > 5 else None
        resp = client.open(url, method=method, headers=headers, json=body)
        allowed = resp.status_code < 400
        leaked = False
        if expect == "deny" and resp.is_json:
            text = json.dumps(resp.get_json())
            leaked = ananya.roll_number in text or rohan.roll_number in text
        ok = (allowed if expect == "allow" else (not allowed and not leaked))
        rows.append({"case": name, "expected": expect, "status": resp.status_code, "correct": ok, "data_leaked": leaked})
    deny_rows = [r for r in rows if r["expected"] == "deny"]
    return {
        "n": len(rows),
        "correct_percent": _pct(sum(r["correct"] for r in rows), len(rows)),
        "unauthorised_blocked": f"{sum(r['correct'] for r in deny_rows)}/{len(deny_rows)}",
        "items": rows,
    }


# ---------------------------------------------------------------------------
# charts (drawn only from the measured numbers above)
# ---------------------------------------------------------------------------
def _charts(report: dict[str, Any], out: Path) -> list[str]:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return []
    files = []

    def save(fig, name):
        path = out / name
        fig.tight_layout()
        fig.savefig(path, dpi=130)
        plt.close(fig)
        files.append(str(path))

    color = "#2563eb"
    ld = report.get("language_detection", {})
    if ld.get("per_language"):
        langs = [l for l in LANG_ORDER if l in ld["per_language"]]
        vals = [ld["per_language"][l]["accuracy_percent"] for l in langs]
        fig, ax = plt.subplots(figsize=(6, 3.4))
        bars = ax.bar([LANG_NAMES[l] for l in langs], vals, color=color)
        ax.bar_label(bars, fmt="%.1f%%")
        ax.set_ylim(0, 110)
        ax.set_ylabel("Accuracy (%)")
        ax.set_title(f"Language detection accuracy (n={ld['n']})")
        save(fig, "language_detection_accuracy.png")

    tok = report.get("tokenization", {})
    if tok.get("per_language") and any(v["mean_subword_fertility"] for v in tok["per_language"].values()):
        langs = [l for l in LANG_ORDER if l in tok["per_language"]]
        vals = [tok["per_language"][l]["mean_subword_fertility"] or 0 for l in langs]
        fig, ax = plt.subplots(figsize=(6, 3.4))
        bars = ax.bar([LANG_NAMES[l] for l in langs], vals, color="#7c3aed")
        ax.bar_label(bars, fmt="%.2f")
        ax.set_ylabel("Subword tokens per word")
        ax.set_title("bge-m3 tokenizer fertility by language")
        save(fig, "tokenizer_fertility.png")

    emb = report.get("embeddings", {})
    if emb.get("cross_lingual_same_meaning"):
        labels = list(emb["cross_lingual_same_meaning"].keys()) + ["Unrelated\n(baseline)"]
        vals = list(emb["cross_lingual_same_meaning"].values()) + [emb["different_meaning_baseline"]]
        fig, ax = plt.subplots(figsize=(6, 3.4))
        bars = ax.bar(labels, vals, color=[color] * (len(vals) - 1) + ["#9ca3af"])
        ax.bar_label(bars, fmt="%.2f")
        ax.set_ylim(0, 1)
        ax.set_ylabel("Cosine similarity to English")
        ax.set_title("Cross-lingual embedding similarity (bge-m3)")
        save(fig, "cross_lingual_similarity.png")

    ret = report.get("retrieval", {})
    if ret.get("per_language"):
        langs = [l for l in LANG_ORDER if l in ret["per_language"]]
        import numpy as np
        x = np.arange(len(langs))
        w = 0.27
        fig, ax = plt.subplots(figsize=(7, 3.6))
        for i, (key, c) in enumerate((("precision", "#2563eb"), ("recall", "#16a34a"), ("mrr", "#f59e0b"))):
            vals = [ret["per_language"][l][key] for l in langs]
            ax.bar(x + (i - 1) * w, vals, w, label=key.upper() if key == "mrr" else f"{key}@k", color=c)
        ax.set_xticks(x, [LANG_NAMES[l] for l in langs])
        ax.set_ylim(0, 1.1)
        ax.legend(loc="lower right", fontsize=8)
        ax.set_title(f"Retrieval quality by language (top-{ret['top_k_chunks']} chunks)")
        save(fig, "retrieval_by_language.png")

    e2e = report.get("end_to_end", {})
    if e2e.get("items"):
        fig, ax = plt.subplots(figsize=(6, 3.4))
        ax.hist([r["response_ms"] for r in e2e["items"]], bins=12, color=color)
        ax.set_xlabel("Response time (ms)")
        ax.set_ylabel("Queries")
        ax.set_title(f"End-to-end response time (n={e2e['n']}, generator={e2e['generator']})")
        save(fig, "response_time_hist.png")
        metrics = {"Source\naccuracy": e2e["source_accuracy_percent"], "Fact\nrelevance": e2e["fact_relevance_percent"],
                   "Grounded-\nness": e2e["groundedness_percent"]}
        ac = report.get("access_control", {})
        if ac.get("correct_percent") is not None:
            metrics["Access\ncontrol"] = ac["correct_percent"]
        fig, ax = plt.subplots(figsize=(6, 3.4))
        bars = ax.bar(list(metrics), list(metrics.values()), color="#0d9488")
        ax.bar_label(bars, fmt="%.1f%%")
        ax.set_ylim(0, 110)
        ax.set_title("End-to-end answer quality")
        save(fig, "answer_quality.png")
    return files


def _markdown(report: dict[str, Any]) -> str:
    L = ["# Evaluation report", "", f"Generated: {report['generated_at']}  ", f"Dataset: `{report['dataset']}`  ",
         f"Embedding model: {report.get('embeddings', {}).get('model', {}).get('model_name', 'n/a')}  ",
         "", "> " + report["provenance"], ""]
    L += ["## Headline numbers", "", "| Metric | Value |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in report["headline"].items()]
    ld = report.get("language_detection", {})
    if ld:
        L += ["", "## Language detection", "", "| Language | n | Accuracy | Base-language accuracy |", "|---|---|---|---|"]
        for lang in LANG_ORDER:
            if lang in ld["per_language"]:
                v = ld["per_language"][lang]
                L.append(f"| {LANG_NAMES[lang]} | {v['n']} | {v['accuracy_percent']}% | {v['base_language_accuracy_percent']}% |")
        if ld["errors"]:
            L += ["", "Misclassified items:", ""]
            L += [f"- `{e['text']}` gold={e['gold']} predicted={e['predicted']}" for e in ld["errors"]]
    tok = report.get("tokenization", {})
    if tok:
        L += ["", "## Tokenisation", "", f"Entity preservation: **{tok['entity_preservation_percent']}%** of {tok['entities_checked']} entities.", "",
              "| Language | Word tokens (mean) | bge-m3 subwords per word | UNK rate |", "|---|---|---|---|"]
        for lang, v in tok["per_language"].items():
            L.append(f"| {LANG_NAMES[lang]} | {v['mean_word_tokens']} | {v['mean_subword_fertility']} | {v['unk_rate_percent']}% |")
    emb = report.get("embeddings", {})
    if emb:
        L += ["", "## Embeddings", "", f"Dimension {emb['dimension']}, mean L2 norm {emb['mean_l2_norm']}, "
              f"{emb['mean_encode_ms_per_query']} ms per query on CPU.", "",
              "| Same question in | Cosine to English |", "|---|---|"]
        L += [f"| {k} | {v} |" for k, v in emb["cross_lingual_same_meaning"].items()]
        L.append(f"| *Unrelated questions (baseline)* | {emb['different_meaning_baseline']} |")
    ret = report.get("retrieval", {})
    if ret and "skipped" not in ret:
        L += ["", "## Retrieval", "", f"Precision@k {ret['precision_at_k']}, Recall@k {ret['recall_at_k']}, "
              f"Hit@1 {ret['hit_at_1']}, MRR {ret['mrr']} over {ret['n_document_queries']} document questions; "
              f"abstention on out-of-scope questions {ret['abstention_accuracy_percent']}% ({ret['n_out_of_scope']} items).", "",
              "| Language | n | P@k | R@k | Hit@1 | MRR |", "|---|---|---|---|---|---|"]
        for lang, v in ret["per_language"].items():
            L.append(f"| {LANG_NAMES[lang]} | {v['n']} | {v['precision']} | {v['recall']} | {v['hit_at_1']} | {v['mrr']} |")
    e2e = report.get("end_to_end", {})
    if e2e and "skipped" not in e2e:
        L += ["", "## End-to-end answers", "", f"Generator: `{e2e['generator']}`. Source accuracy {e2e['source_accuracy_percent']}%, "
              f"fact relevance {e2e['fact_relevance_percent']}%, groundedness {e2e['groundedness_percent']}%. "
              f"Latency mean {e2e['latency_ms']['mean']} ms, p95 {e2e['latency_ms']['p95']} ms.", "",
              "| ID | Lang | Expected | Used | Facts | Grounded | ms |", "|---|---|---|---|---|---|---|"]
        for r in e2e["items"]:
            L.append(f"| {r['id']} | {r['language']} | {r['expected_source']} | {r['used_source']} | "
                     f"{'yes' if r['facts_present'] else 'NO'} | {'yes' if r['grounded'] else 'NO ' + ','.join(r['unsupported_numbers'])} | {r['response_ms']} |")
    for key, title in (("heldout", "Held-out v2 (evaluated once, no tuning)"), ("heldout_v1", "Held-out v1 (used for fixes - optimistic)")):
      ho = report.get(key) or {}
      if ho:
        L += ["", f"## {title}", "", f"> {ho.get('note')}", ""]
        if ho["language_detection"]["errors"]:
            L += ["Language errors: " + "; ".join(f"`{e['text']}` -> {e['predicted']}" for e in ho["language_detection"]["errors"]), ""]
        for r in (ho.get("end_to_end") or {}).get("items", []):
            L.append(f"- {r['id']} ({r['language']}) expected {r['expected_source']}, used {r['used_source']}, "
                     f"facts {'yes' if r['facts_present'] else 'NO'}, grounded {'yes' if r['grounded'] else 'NO'}: {r['query']}")
    ac = report.get("access_control", {})
    if ac and "skipped" not in ac:
        L += ["", "## Access control", "", "| Case | Expected | HTTP status | Correct |", "|---|---|---|---|"]
        L += [f"| {r['case']} | {r['expected']} | {r['status']} | {'yes' if r['correct'] else 'NO'} |" for r in ac["items"]]
    L += ["", "## Limitations", "",
          "- Small, author-written dataset over fictional documents; numbers are indicative only.",
          "- Groundedness is a numeric-consistency check, not a human judgement of meaning.",
          "- Romanized (code-mixed) detection relies on a lexicon of common words; unseen spellings can be missed.",
          "- Without GEMINI_API_KEY the generator is the grounded extractive fallback; Gemini answers are not measured here.", ""]
    return "\n".join(L)


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------
def run_evaluation(output_dir: str | None = None, use_llm: bool = False, quick: bool = False) -> dict[str, Any]:
    from flask import current_app

    from backend.services.query_service import get_rag_chain
    from rag_pipeline.embedding_generator import get_embedding_generator

    out = Path(output_dir) if output_dir else DEFAULT_OUTPUT
    out.mkdir(parents=True, exist_ok=True)
    dataset = _load_dataset()

    llm_disabled = False
    if not use_llm and current_app.config.get("GEMINI_API_KEY"):
        # keep runs reproducible and free unless --use-llm is given
        chain = get_rag_chain()
        llm = chain.llm
        if hasattr(llm, "api_key"):
            llm_disabled, saved_key = True, llm.api_key
            llm.api_key = ""

    embedder = get_embedding_generator()
    embedder.load()
    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": str(DATASET_PATH.relative_to(Config.PROJECT_ROOT)),
        "provenance": dataset["provenance"],
        "quick": quick,
    }
    print("[1/6] language detection ...")
    report["language_detection"] = evaluate_language_detection(dataset["language_detection"])
    print("[2/6] tokenisation ...")
    report["tokenization"] = evaluate_tokenization(dataset, embedder)
    print("[3/6] embeddings ...")
    report["embeddings"] = evaluate_embeddings(dataset, embedder)
    print("[4/6] retrieval ...")
    chain = get_rag_chain()
    if chain.retriever.vector_store.index_path.exists():
        report["retrieval"] = evaluate_retrieval(dataset["rag_queries"], chain.retriever, Config.RAG_TOP_K)
    else:
        report["retrieval"] = {"skipped": "FAISS index not found. Run: python run.py ingest-samples"}
    if quick:
        report["end_to_end"] = {"skipped": "--quick"}
    else:
        print("[5/6] end-to-end answers ...")
        report["end_to_end"] = evaluate_end_to_end(dataset["rag_queries"])
    for key in ("heldout", "heldout_v1"):
        if not dataset.get(key):
            continue
        print(f"[+] {key} ...")
        ho = dataset[key]
        held: dict[str, Any] = {"note": ho.get("note"), "frozen_at": ho.get("frozen_at")}
        held["language_detection"] = evaluate_language_detection(ho["language_detection"])
        if "skipped" not in report["retrieval"]:
            held["retrieval"] = evaluate_retrieval(ho["rag_queries"], chain.retriever, Config.RAG_TOP_K)
        if not quick:
            held["end_to_end"] = evaluate_end_to_end(ho["rag_queries"])
        report[key] = held
    print("[6/6] access control ...")
    report["access_control"] = evaluate_access_control(current_app)

    if llm_disabled:
        chain.llm.api_key = saved_key

    ret, e2e = report["retrieval"], report["end_to_end"]
    report["headline"] = {
        "Language detection accuracy": f"{report['language_detection']['accuracy_percent']}% (n={report['language_detection']['n']})",
        "Entity preservation": f"{report['tokenization']['entity_preservation_percent']}%",
        "Cross-lingual similarity (same / unrelated)": f"{report['embeddings']['cross_lingual_same_meaning_overall']} / {report['embeddings']['different_meaning_baseline']}",
        "Retrieval precision@k": ret.get("precision_at_k", "skipped"),
        "Retrieval recall@k": ret.get("recall_at_k", "skipped"),
        "Retrieval MRR": ret.get("mrr", "skipped"),
        "Out-of-scope abstention": f"{ret.get('abstention_accuracy_percent', 'skipped')}%",
        "Answer source accuracy": f"{e2e.get('source_accuracy_percent', 'skipped')}%",
        "Answer fact relevance": f"{e2e.get('fact_relevance_percent', 'skipped')}%",
        "Answer groundedness": f"{e2e.get('groundedness_percent', 'skipped')}%",
        "Mean response time": f"{e2e.get('latency_ms', {}).get('mean', 'skipped')} ms",
        "Access-control checks correct": f"{report['access_control'].get('correct_percent', 'skipped')}%",
    }
    for key, label in (("heldout", "HELD-OUT v2 (unbiased)"), ("heldout_v1", "Held-out v1 (used for fixes)")):
        ho = report.get(key) or {}
        if not ho:
            continue
        hr, he = ho.get("retrieval", {}), ho.get("end_to_end", {})
        report["headline"].update({
            f"{label} language detection": f"{ho['language_detection']['accuracy_percent']}% (n={ho['language_detection']['n']})",
            f"{label} retrieval P@k / R@k / MRR": f"{hr.get('precision_at_k')} / {hr.get('recall_at_k')} / {hr.get('mrr')}",
            f"{label} abstention": f"{hr.get('abstention_accuracy_percent')}%",
            f"{label} source / facts / grounded": f"{he.get('source_accuracy_percent')}% / {he.get('fact_relevance_percent')}% / {he.get('groundedness_percent')}%",
        })
    report["charts"] = _charts(report, out)
    json_path, md_path = out / "evaluation_report.json", out / "evaluation_report.md"
    report["artifacts"] = {"report_json": str(json_path), "report_md": str(md_path)}
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    md_path.write_text(_markdown(report), encoding="utf-8")
    return report
