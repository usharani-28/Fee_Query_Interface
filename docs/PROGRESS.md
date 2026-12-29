# Project progress checklist

Status as of 26 Dec 2026. "Verified" = executed on this machine, not just written.

| # | Phase | Status | Evidence |
|---|---|---|---|
| 1 | Environment inspection | Done | Python 3.12 venv, Node 24, npm 11, PostgreSQL 17, 15.7 GB RAM, Intel CPU (no CUDA) |
| 2 | Structure & dependencies | Done | `backend/requirements.txt` pinned and resolvable; `npm run build` OK; eslint clean |
| 3 | PostgreSQL configuration | Verified | project-local cluster on 5433 (`run.py db-status`) |
| 4 | Schema & relationships | Verified | 19 tables, FKs, unique/check constraints, NUMERIC money (`test_database.py`) |
| 5 | Auth & RBAC | Verified | `test_auth.py`, role checks in backend decorators |
| 6 | Student dashboard | Verified | browser check + `test_student.py` |
| 7 | Parent dashboard (`parent@<ROLL>`) | Verified | browser check (multi-child selector) + `test_parent.py` |
| 8 | Admin dashboard | Verified | browser check + `test_admin.py` |
| 9 | Multilingual NLP & tokenisation | Verified | `test_multilingual.py`, `test_tokenization.py`, notebook 02 |
| 10 | PDF processing | Verified | 7 sample PDFs processed, `test_rag.py`, notebook 01 |
| 11 | bge-m3 + FAISS | Verified | 18 vectors, 1024-d, persisted; notebook 03 |
| 12 | RAG pipeline | Verified | relevance guard + programme guard, sources, not-found message; notebook 04 |
| 13 | Gemini integration | Implemented, **not verified** | needs `GEMINI_API_KEY`; extractive fallback verified |
| 14 | Chat history & notifications | Verified | tests + browser |
| 15 | Frontend–backend integration | Verified | all three roles exercised in browser, no console errors |
| 16 | Analytics & evaluation | Verified | `run.py evaluate`, `data/evaluation/results/`, notebook 05 |
| 17 | Security & testing | Verified | 149 pytest tests passing |
| 18 | Documentation & demo | Done | README, docs/API.md, docs/DEMO_GUIDE.md |

## Changes made in the completion pass (26 Dec 2026)
- Fixed 2 stale test assertions; filled 4 empty test files and added `test_admin.py`, `test_database.py` (22 → 139 tests).
- Added `/api/fees` CRUD aliases required by the spec.
- Fixed: Hindi/code-mixed late-fee questions routed to personal records or returning nothing (policy-topic intent rule, romanized stopwords in the relevance guard).
- Fixed: questions about programmes not in the documents (MBA, PhD, MCA …) were answered from the B.Tech brochure (programme-mismatch guard).
- Security: SQL snapshot no longer contains password/invitation hashes; seeder hashes each account with its own salt.
- Added missing `PyJWT` dependency and pinned all versions.
- Wrote the evaluation harness (`backend/scripts/evaluate_system.py`), labelled dataset with a held-out split, executed notebooks, scripts/, root `.env.example`, README and docs.
- Removed unused frontend code; ESLint now passes.

## Weakness-fixing pass (26 Dec 2026, after held-out v1)
- `multilingual/language_detector.py`: added romanized Telugu/Hindi/Tamil ability, refund and "per day" words.
- `multilingual/translation.py`: extended the native-script term dictionaries (caution, deposit, cheque, cash, late, per day, …). Added stem-prefix matching for case-inflected words ("தாமதக்" → late).
- `rag_pipeline/retriever.py`: a strong cosine score now also needs at least one shared content word. Romanized grammar words no longer count as content terms.
- `backend/services/response_service.py`:
  - Added payment-method and exam-subtype (supplementary/backlog/revaluation) intents that route to documents.
  - The direct-answer sentence is now chosen by IDF-weighted word and phrase overlap.
  - PDF headings glued to the next sentence are stripped.
- `backend/scripts/evaluate_system.py`: number facts must now match as whole numbers. Held-out v1 and v2 are reported separately.
- `data/evaluation/eval_dataset.json`: v1 frozen as `heldout_v1`; a new 20-question `heldout` (v2) was added.
- 10 new regression tests (139 → 149).

## Open items / future work
- Detect code-mixing from a single romanized Indic word in short English-heavy queries.
- Better sentence selection for multi-clause questions (held-out v2 V10).
- Evaluate Gemini once a key is available (`run.py evaluate --use-llm`).
- Optional OCR for scanned PDFs; frontend code-splitting (bundle is 503 kB).
- The live demo DB still holds the older shared-salt hashes until the next `seed-demo --reset`.
