"""RAG pipeline: PDF extraction, chunking, embeddings, FAISS persistence, retrieval,
source attribution, missing-information handling and deleted-document exclusion.

Uses the deterministic FakeEmbeddingGenerator from tests/support.py (fast on CPU);
real bge-m3 retrieval quality is measured separately by `python run.py evaluate`.
"""
from __future__ import annotations

import io

import numpy as np

from rag_pipeline.document_loader import compute_file_hash, extract_pdf, is_valid_pdf_bytes
from rag_pipeline.prompt_template import build_prompt
from rag_pipeline.retriever import passes_relevance_guard, program_mismatch
from rag_pipeline.text_chunker import chunk_pages
from rag_pipeline.text_cleaner import clean_pages, clean_text
from rag_pipeline.vector_store import VectorStore
from tests.support import FAKE_DIM, FAKE_MODEL_NAME, make_pdf_bytes

NOT_FOUND = "I could not find this information in the available fee documents"

REFUND_TEXT = (
    "Fee Refund Policy 2026-2027 (fictional test document).\n"
    "If a student withdraws before the commencement of classes, 90 percent of the tuition fee is refunded.\n"
    "The caution deposit of Rs. 5,000 is refundable after no-dues clearance."
)
LATE_TEXT = (
    "Payment Guidelines 2026-2027 (fictional test document).\n"
    "A late fee of Rs. 50 per day is charged after a fee deadline, up to a maximum of Rs. 2,000."
)


def _upload(client, helpers, token, data: bytes, name: str, **form):
    payload = {"file": (io.BytesIO(data), name), **form}
    resp = client.post("/api/documents/upload", data=payload, headers=helpers.bearer(token),
                       content_type="multipart/form-data")
    return resp, helpers.json_body(resp)


# --------------------------------------------------------------------------- unit level
def test_pdf_extraction_cleaning_and_chunking(tmp_path):
    pdf = tmp_path / "refund_policy_2026-2027.pdf"
    pdf.write_bytes(make_pdf_bytes([REFUND_TEXT, LATE_TEXT]))
    assert is_valid_pdf_bytes(pdf.read_bytes())
    assert not is_valid_pdf_bytes(b"hello, not a pdf")
    extracted = extract_pdf(pdf)
    assert extracted["page_count"] == 2
    assert "90 percent" in extracted["pages"][0]["text"]
    chunks = chunk_pages(clean_pages(extracted["pages"]))
    assert chunks and {c["page_number"] for c in chunks} == {1, 2}
    assert [c["chunk_index"] for c in chunks] == list(range(len(chunks)))
    assert all(c["content_hash"] and c["token_count"] > 0 for c in chunks)
    assert compute_file_hash(pdf) == compute_file_hash(pdf.read_bytes())


def test_text_cleaner_removes_noise_but_keeps_amounts():
    cleaned = clean_text("Tuition   fee\u00a0is  Rs. 90,000 .\n\n\n\nPage 1 of 3\nHostel Rs. 30,000")
    assert "Rs. 90,000" in cleaned and "Rs. 30,000" in cleaned
    assert "   " not in cleaned


def test_long_text_is_split_into_multiple_bounded_chunks():
    long_page = " ".join(f"Clause {i}: the hostel fee rule number {i} applies to all students." for i in range(120))
    chunks = chunk_pages([{"page_number": 1, "text": long_page}])
    assert len(chunks) > 1
    assert max(c["char_count"] for c in chunks) < 4000


def test_vector_store_add_search_persist_and_remove(tmp_path, embedding_generator):
    store = VectorStore(index_dir=tmp_path / "idx", meta_dir=tmp_path / "meta", embedding_model=FAKE_MODEL_NAME)
    store.reset(FAKE_DIM, FAKE_MODEL_NAME)
    texts = ["hostel fee thirty thousand", "late fee fifty per day", "merit scholarship cgpa nine"]
    vectors = embedding_generator.encode(texts)
    store.add([101, 102, 103], vectors)
    hits = store.search(embedding_generator.encode("late fee per day"), 2)
    assert hits[0][0] == 102
    # persisted: a fresh store instance reads the same index from disk
    reopened = VectorStore(index_dir=tmp_path / "idx", meta_dir=tmp_path / "meta", embedding_model=FAKE_MODEL_NAME)
    reopened.load()
    assert reopened.count == 3
    reopened.remove([102])
    assert 102 not in [cid for cid, _ in reopened.search(embedding_generator.encode("late fee per day"), 3)]


def test_embeddings_are_normalised(embedding_generator):
    v = embedding_generator.encode(["hostel fee", "refund policy"])
    assert v.shape == (2, FAKE_DIM)
    assert np.allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-5)


def test_program_mismatch_guard_rejects_unoffered_programmes():
    class Doc:
        title, filename, category = "Fee Brochure 2026-2027 (B.Tech Overview)", "fee_brochure.pdf", "brochure"
    content = "B.Tech CSE tuition fee Rs. 90,000. Hostel fee Rs. 30,000."
    assert program_mismatch("What is the fee for the MBA program?", None, Doc, content)
    assert program_mismatch("एमबीए की फीस कितनी है?", None, Doc, content)
    assert not program_mismatch("What is the B.Tech tuition fee?", None, Doc, content)
    assert not program_mismatch("What is the hostel fee?", None, Doc, content)
    assert not passes_relevance_guard("What is the fee for the MBA program?", None, 0.99, Doc, content)


def test_prompt_forbids_fabrication_and_separates_sources():
    system, user = build_prompt("What is the late fee?", {"language": "en", "base_language": "en"},
                                "RECORDS: outstanding 40000", "[1] Late fee Rs. 50 per day", 1)
    text = (system + user).lower()
    assert "could not find this information" in text
    assert "records" in text and "[1]" in user


# --------------------------------------------------------------------------- integration
def test_upload_process_retrieve_and_attribute_sources(client, helpers, base):
    admin = base["tokens"]["admin"]
    resp, body = _upload(client, helpers, admin, make_pdf_bytes(REFUND_TEXT), "refund_policy_2026-2027.pdf",
                         title="Refund Policy 2026-2027", category="refund_policy", academic_year="2026-2027")
    assert resp.status_code == 201, body
    doc = body["data"]["document"]
    assert body["data"]["processed"] is True
    assert doc["status"] == "processed" and doc["chunk_count"] >= 1

    chat = client.post("/api/student/chat", json={"message": "What is the refund if I withdraw before classes start?"},
                       headers=helpers.bearer(base["tokens"]["ananya"]))
    data = helpers.json_body(chat)["data"]
    assert data["documents_used"] is True
    assert "90 percent" in data["answer"]
    doc_sources = [s for s in data["sources"] if s["type"] == "document"]
    assert doc_sources and "Refund Policy" in (doc_sources[0].get("label") or doc_sources[0].get("title") or "")
    assert any(s.get("page") == 1 or s.get("page_number") == 1 for s in doc_sources)


def test_missing_information_returns_standard_not_found_message(client, helpers, base):
    _upload(client, helpers, base["tokens"]["admin"], make_pdf_bytes(LATE_TEXT), "payment_guidelines_2026-2027.pdf",
            title="Payment Guidelines", category="payment_guideline")
    chat = client.post("/api/student/chat", json={"message": "What is the parking fee for cars on campus?"},
                       headers=helpers.bearer(base["tokens"]["ananya"]))
    data = helpers.json_body(chat)["data"]
    assert NOT_FOUND in data["answer"]
    assert data["documents_used"] is False


def test_duplicate_and_invalid_uploads_are_rejected(client, helpers, base):
    admin = base["tokens"]["admin"]
    pdf = make_pdf_bytes(LATE_TEXT)
    first, _ = _upload(client, helpers, admin, pdf, "guidelines.pdf")
    assert first.status_code == 201
    dup, body = _upload(client, helpers, admin, pdf, "guidelines-copy.pdf")
    assert dup.status_code == 409 and body["error"]["code"] == "DUPLICATE_DOCUMENT"
    fake, body = _upload(client, helpers, admin, b"MZ\x90\x00 not a pdf", "virus.pdf")
    assert fake.status_code in (400, 415, 422), body
    wrong_ext, body = _upload(client, helpers, admin, b"hello", "notes.txt")
    assert wrong_ext.status_code in (400, 415, 422), body


def test_deleted_document_never_appears_in_retrieval(client, helpers, base):
    admin = base["tokens"]["admin"]
    _, body = _upload(client, helpers, admin, make_pdf_bytes(LATE_TEXT), "payment_guidelines_2026-2027.pdf",
                      title="Payment Guidelines", category="payment_guideline")
    assert "data" in body, body
    doc_id = body["data"]["document"]["id"]
    ask = {"message": "What is the late fee per day?"}
    before = helpers.json_body(client.post("/api/student/chat", json=ask, headers=helpers.bearer(base["tokens"]["ananya"])))["data"]
    assert "50 per day" in before["answer"]

    assert client.delete(f"/api/documents/{doc_id}", headers=helpers.bearer(admin)).status_code == 200
    after = helpers.json_body(client.post("/api/student/chat", json=ask, headers=helpers.bearer(base["tokens"]["ananya"])))["data"]
    assert "50 per day" not in after["answer"]
    assert NOT_FOUND in after["answer"]


def test_rebuild_index_restores_retrieval_without_duplicates(client, helpers, base):
    admin = base["tokens"]["admin"]
    _upload(client, helpers, admin, make_pdf_bytes(LATE_TEXT), "payment_guidelines_2026-2027.pdf")
    first = helpers.json_body(client.post("/api/documents/rebuild-index", headers=helpers.bearer(admin)))["data"]
    second = helpers.json_body(client.post("/api/documents/rebuild-index", headers=helpers.bearer(admin)))["data"]
    assert first["indexed_chunks"] == second["indexed_chunks"] >= 1


def test_non_admin_cannot_upload_or_delete_documents(client, helpers, base):
    resp, _ = _upload(client, helpers, base["tokens"]["ananya"], make_pdf_bytes(LATE_TEXT), "x.pdf")
    assert resp.status_code == 403
    resp, _ = _upload(client, helpers, base["tokens"]["parent1"], make_pdf_bytes(LATE_TEXT), "x.pdf")
    assert resp.status_code == 403


# --- regressions from held-out evaluation v1 -------------------------------------------
class _Doc:
    title, filename, category = "Fee Structure 2026-2027", "fee_structure.pdf", "fee_structure"


def test_strong_score_without_any_shared_content_word_is_rejected():
    lab = "The laboratory fee is Rs. 8,000 per academic year for B.Tech programs with laboratory courses."
    assert not passes_relevance_guard("Is there a fee for the campus gym membership?", None, 0.59, _Doc, lab)
    assert passes_relevance_guard("What is the laboratory fee?", None, 0.59, _Doc, lab)


def test_romanized_grammar_words_do_not_block_relevant_passages():
    text = "Students may pay fees at the fee office by cash, by cheque, by demand draft or by card."
    assert passes_relevance_guard("cheque tho pay cheyyocha?", "cheque with pay can?", 0.47, _Doc, text)


def test_direct_answer_prefers_sentence_matching_question_phrase():
    from backend.services.response_service import build_docs_answer

    exam = {"content": "A late examination fee of Rs. 100 is charged up to 7 days after the last date. "
                       "The backlog examination fee is Rs. 300 per paper.", "score": 0.60, "source_label": "exam circular"}
    guide = {"content": "A late fee of Rs. 50 per day is charged after a fee deadline, up to a maximum of Rs. 2,000.",
             "score": 0.59, "source_label": "payment guidelines"}
    out = build_docs_answer([exam, guide], "en", ["late", "per", "day"], query_text="What is the late fee per day?")
    assert "Rs. 50 per day" in out["primary_quote"]


def test_glued_pdf_heading_is_removed_from_quotes():
    from backend.services.response_service import _clean_snippet_sentence

    assert _clean_snippet_sentence(
        "Hostel, Transport and Caution Deposit Refunds Hostel fee is refunded on a pro-rata monthly basis."
    ).startswith("Hostel fee is refunded")
    keep = "The caution deposit of Rs. 5,000 is refundable in full after no-dues clearance."
    assert _clean_snippet_sentence(keep) == keep
