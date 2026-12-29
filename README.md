# Education Fee Query Assistant — RAG + Multilingual Tokenization

An academic project: a web portal where **students, parents and fee-office administrators** ask
fee questions in **English, Telugu, Hindi, Tamil or code-mixed language** ("Hostel fee details cheppu",
"Total fees kitna hai?") and get answers that are grounded in two sources only:

1. **Authorized PostgreSQL records** for personal questions (my pending fee, my payments, my child's dues).
2. **Institutional fee PDFs** retrieved by RAG (BAAI/bge-m3 embeddings + FAISS) for policy questions (refunds, late fee, scholarships).

If neither source contains the answer, the assistant says:
*"I could not find this information in the available fee documents. Please contact the college administration."*

> **All data shipped with this project is fictional demonstration data** ("Demo Institute of Technology").
> No amount in it is a real college fee.

---

## 1. Technology

| Layer | Used |
|---|---|
| Frontend | React 19, Vite 8, Bootstrap 5, React Router 7, Axios, React Icons |
| Backend | Python 3.12, Flask 3.1, Flask-CORS, PyJWT, SQLAlchemy 2.1, psycopg 3 |
| Database | PostgreSQL 17 (`fee_query_assistant`, tests use `fee_query_assistant_test`) |
| Embeddings | `BAAI/bge-m3` via sentence-transformers (1024-d, CPU) |
| Vector store | FAISS `IndexIDMap2(IndexFlatIP)`, persisted in `vector_db/` |
| Generation | Google Gemini (`google-genai`, `gemini-2.5-flash`) when `GEMINI_API_KEY` is set; otherwise a deterministic **extractive** answer builder that only quotes retrieved text / DB values |
| PDF | PyMuPDF |
| RAG helpers | LangChain text splitters / community loaders |

## 2. Folder layout

```
backend/            Flask app: routes/ (HTTP), controllers/, services/ (business logic),
                    database/ (models, connection), utils/ (auth, validation, rate limit), scripts/
frontend/           React app: pages/ (public, student, parent, admin), components/, context/, services/api.js
multilingual/       language_detector, language_mapper, text_normalizer, tokenizer, translation, transliteration
rag_pipeline/       document_loader, text_cleaner, text_chunker, embedding_generator, vector_store,
                    retriever (relevance guard), prompt_template, llm_generator (Gemini), rag_chain
database/           schema.sql (canonical schema), seed_data.sql (demo snapshot, secrets redacted), pgdata/ (local cluster, gitignored)
data/documents/     samples/ (fictional fee PDFs), uploads/ (admin uploads, UUID names)
data/evaluation/    eval_dataset.json (labelled set) + results/ (report + charts)
data/sample_queries multilingual demo questions
vector_db/          faiss_index/ + metadata/ (persisted index)
notebooks/          01..05 executed notebooks (document processing → evaluation)
tests/              pytest suite (139 tests)
scripts/            setup_database.py, create_admin.py, run_all.py, build_notebooks.py
run.py              command-line entry point (see §4)
docs/               API.md, DEMO_GUIDE.md, PROGRESS.md
```

## 3. Setup (Windows, PowerShell) — exact commands

Prerequisites: **Python 3.12** (3.14 is not yet supported by PyTorch), Node.js 20+, PostgreSQL 17 binaries
(installed at `C:\Program Files\PostgreSQL\17`), ~4 GB free disk for the bge-m3 model.

```powershell
cd E:\Fee-Query-Assistant
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend; npm install; cd ..
```

Configuration: copy `backend\.env.example` to `backend\.env` and set `SECRET_KEY`, `JWT_SECRET_KEY`
and `DATABASE_URL` (generate secrets with `python -c "import secrets; print(secrets.token_urlsafe(48))"`).
On this machine `backend\.env` already exists and points at a **project-local PostgreSQL cluster on port 5433**
(`database\pgdata`), so the system PostgreSQL service on 5432 is not touched.

Database (idempotent, never drops anything):

```powershell
.\venv\Scripts\python.exe scripts\setup_database.py
```

First administrator (there is no public admin registration):

```powershell
.\venv\Scripts\python.exe scripts\create_admin.py --email admin@college.edu --name "Fee Admin" --prompt-password
```

Optional fictional demo data (students, parents, fees, payments, sample PDFs indexed in FAISS) — only into an empty database:

```powershell
.\venv\Scripts\python.exe run.py seed-demo
```

The demo logins are written to `DEMO_CREDENTIALS.md` (gitignored, local only).

Optional — enable Gemini: put a key from https://aistudio.google.com/apikey into `GEMINI_API_KEY` in `backend\.env`
and restart the API. Without it everything works with the extractive generator.

## 4. Run

Everything at once (DB + API on :5000 + frontend on :5173):

```powershell
.\venv\Scripts\python.exe scripts\run_all.py
```

Or separately, in two terminals:

```powershell
.\venv\Scripts\python.exe run.py serve
```

```powershell
cd frontend; npm run dev
```

Open http://localhost:5173. The first chatbot question that needs documents loads bge-m3 (~30–40 s on this laptop's CPU); later ones are fast.

Other `run.py` commands: `init-db`, `start-db`, `stop-db`, `db-status`, `ingest-samples`, `rebuild-index`,
`warmup`, `evaluate`, `generate-samples`, `seed-demo --reset` (**destructive**: replaces all data).

## 5. Tests, evaluation, notebooks

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

Last run: **139 passed** (≈3.5 min). Tests use the separate `fee_query_assistant_test` database and refuse to run against any other,
and a deterministic fake embedder so they are fast; real-model quality is measured by the evaluation instead.

| File | Covers |
|---|---|
| test_auth.py | registration vs. roster, login, weak passwords, tampered/expired tokens, logout revocation, rate limiting, SQL-injection-style input |
| test_student.py | dashboard, fees, payments, profile, grounded chat, notifications, cannot target other students |
| test_parent.py | `parent@<ROLL>` login, multi-child selection, unlinked-child denial, receipts, invitations, mapping revocation |
| test_admin.py | dashboard/analytics, student & parent management, login-ID rules, password reset, mapping, fee CRUD (`/api/fees`), payments, categories, role restrictions |
| test_database.py | connection, tables, NUMERIC money columns, unique/check constraints, many-to-many mapping, cascades, no hashes in the SQL snapshot |
| test_multilingual.py | detection for every labelled EN/TE/HI/TA/code-mixed item, normalisation (native digits, invisible chars), hints, transliteration |
| test_tokenization.py | entity preservation (roll numbers, amounts, dates, codes, years), Indic word integrity |
| test_rag.py | PDF extraction, cleaning, chunking, FAISS add/search/persist/remove, programme guard, prompt rules, upload→retrieve→sources, not-found, duplicate/invalid uploads, deleted documents excluded, index rebuild |
| test_api.py | health, JSON 404/405/validation errors, language endpoints, chat-session ownership, no secrets in responses, CORS |

Evaluation with the **real** bge-m3 model, FAISS index and demo database:

```powershell
.\venv\Scripts\python.exe run.py evaluate
.\venv\Scripts\python.exe scripts\build_notebooks.py
```

Results go to `data/evaluation/results/` (`evaluation_report.md`, JSON, PNG charts). Latest runs (26 Dec 2026):

| Metric | Dev set | Held-out v1, before fixes | **Held-out v2, first run (unbiased)** |
|---|---|---|---|
| Language detection accuracy | 100% (n=54) | 83.3% (n=12) | **92.9%** (n=14) |
| Retrieval precision@k / recall@k / MRR | 0.65 / 0.96 / 1.00 | 0.68 / 0.74 / 0.82 | **0.61 / 0.97 / 0.97** |
| Abstention on out-of-scope questions | 100% (5) | 66.7% (3) | **100%** (3) |
| Answer used correct source | 100% | 75% | **85%** |
| Answer contains expected fact | 93.5% | 76.9% | **94.1%** |
| Groundedness (no number absent from evidence) | 100% | 100% | **100%** |
| Access-control checks (11 real HTTP cases) | 100% | — | — |

How the held-out sets were used:
1. **v1** was scored once. Its failures were then diagnosed and fixed (see `docs/PROGRESS.md`), so v1 now scores 100% and is no longer an honest estimate.
2. **v2** (20 new questions) was then written and scored once: the "first run" column above (saved in `evaluation_report_v2_first_run.*`).
3. That run exposed one more bug: "supplementary exam fee" was answered from the student's own exam-fee record. After fixing it, v2 source accuracy reads 100%, but that figure is tuned. **Quote the first-run column.**

The dev "expected fact" score fell from 100% to 93.5% because the checker got stricter. It used to accept a number found inside a longer number ("1500" inside "150000"). Two Telugu/Tamil "exam fee how much?" items now count as misses: they answer with the student's own ₹3,000 exam-fee record instead of the ₹1,500 circular amount.

Other measurements:
- Entity preservation is 100%.
- bge-m3 gives the same question in different languages a cosine similarity of 0.78–0.86, against 0.57 for unrelated questions.
- Embedding one query takes about 57 ms on CPU.
- A warm end-to-end answer takes about 18 ms on average.

All sets are small, author-written, and use fictional documents.

## 6. Security summary

- Passwords hashed with salted scrypt (per account); never returned by any API (tested).
- JWT with per-user token version → logout / password change / deactivation revoke all tokens.
- Role checks on every route in the backend (`student_required`, `parent_required`, `admin_required`), not only in React.
- Parent access always re-resolved from `parent_student_mapping` on the server; a `student_id` from the browser is never trusted.
- Parent login IDs must be `parent@<ROLL>` where ROLL belongs to a linked student; created only by an admin or a single-use, hashed, expiring invitation.
- No public admin registration; admins come from `create_admin.py`.
- Uploads: PDF magic-byte check, size limit (`MAX_UPLOAD_MB`), SHA-256 duplicate rejection, UUID file names.
- SQLAlchemy parameterised queries; input validation; uniform JSON errors without stack traces; login rate limiting; CORS allow-list.
- Secrets only in `backend/.env` (gitignored). `database/seed_data.sql` has password and invitation hashes **redacted**.

## 7. Known limitations

- **Romanized Indic detection is lexicon-based.** Short queries made almost entirely of English words are still detected as English, for example "scholarship last date eppo?" (only one Tamil word).
- **Some multi-clause questions get a neighbouring sentence.** For Hindi "can one get two scholarships at once?", the answer quoted the merit-scholarship rule instead of the "only one scholarship" rule (held-out v2).
- **Extractive mode quotes English passages.** Without Gemini, document answers are not translated; only the headers are localized.
- **Ambiguous "exam fee?" questions from a logged-in student** answer with the student's own exam-fee record, not the circular's per-semester amount.
- **Gemini answers are implemented but were not evaluated**, because no API key was configured during development.
- **No OCR.** Scanned PDFs are rejected with a clear message ("no extractable text").
- **No online payment gateway.** Payments are fee-office records entered by an admin.
- **CPU only.** bge-m3 takes about 30–40 s to load and uses about 2.3 GB of RAM.

Fixed after held-out v1 (each has a regression test):
- Romanized Tamil/Telugu "thirumba kidaikuma" and "cheyyocha" are now recognised.
- Telugu/Tamil native-script "caution deposit" and "late fee per day" questions are now answered. This uses a native-word stem match and an extended term dictionary.
- Cheque and demand-draft questions now go to the payment guidelines.
- "Gym membership fee?" now abstains. A high similarity score alone is no longer enough.
- The direct-answer line is now chosen by rare-word and phrase match, so "late fee per day" quotes the ₹50/day rule.

See `docs/API.md` for every endpoint, `docs/DEMO_GUIDE.md` for a presentation script, and `docs/PROGRESS.md` for the checklist.
