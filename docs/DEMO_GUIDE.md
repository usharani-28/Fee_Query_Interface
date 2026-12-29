# Demonstration guide (≈15 minutes)

Before the demo:

```powershell
cd E:\Fee-Query-Assistant
.\venv\Scripts\python.exe scripts\run_all.py
```

Open http://localhost:5173. Demo logins are in `DEMO_CREDENTIALS.md` (local, gitignored).
Ask one document question in advance so the bge-m3 model is already loaded (~30–40 s the first time).
Say up front: **all institutions, people and amounts are fictional.**

## 1. Landing page (1 min)
Show the three entry points (Student / Parent / Admin) and the About / Features pages.

## 2. Student (4 min) — `ananya.sharma@demo.feeassistant.local`
1. Dashboard: total ₹1,48,000, paid ₹1,08,000, outstanding ₹40,000, next due date.
2. Fee overview and Payment history (download a receipt PDF).
3. Chat:
   - `How much fee is pending?` → ₹40,000 from **PostgreSQL records** (source chip says so).
   - `నా ఫీజు ఎంత బాకీ ఉంది?` → same answer, in Telugu.
   - `Hostel fee details cheppu.` → code-mixed Telugu-English; hostel ₹30,000 / paid ₹15,000.
   - `What is the refund if I withdraw before classes start?` → 90%, **source: Refund Policy, page 1**.
   - `What is the fee for the MBA program?` → standard "could not find" message (no hallucination).
4. Open Sessions → chat history is stored.

## 3. Parent (3 min) — `parent@2300030001`
1. Point out the login ID format `parent@<STUDENT_ROLL_NUMBER>`; the roll number is *not* the password.
2. Child selector: Ananya and Rohan (multi-child). Switch child → figures change.
3. Chat: `मेरे बच्चे की कितनी फीस बाकी है?` → Hindi answer for the selected child only.
4. Mention access control: the server re-checks the mapping on every request (11/11 access-control checks in the evaluation).

## 4. Admin (4 min) — `admin@demo.feeassistant.local`
1. Dashboard: billed, collected, outstanding, documents, query counts.
2. Students: search `2300030003`. Parents: show login IDs and linked children. Mapping page.
3. Fees: categories, structures, record a verified payment → student's balance updates.
4. Documents: model `BAAI/bge-m3`, 1024-d, FAISS vectors; upload a PDF, show status, chunks; "Rebuild index".
5. Analytics: queries by language, grounded rate, response times.

## 5. Evaluation (3 min)
Open `data/evaluation/results/evaluation_report.md` or `notebooks/05_evaluation.ipynb`:
- language detection, retrieval precision/recall/MRR, groundedness, access control, charts;
- explain **development vs held-out** numbers and the limitations section in the README.

## Likely questions
- *Why do some answers say "Extractive fallback"?* No Gemini key configured; the fallback only quotes retrieved text or DB values. Add `GEMINI_API_KEY` to `backend/.env` to switch to Gemini.
- *Can a parent see another child?* No — mapping is checked server-side; tests `test_parent.py` and the evaluation's access-control section verify it.
- *What if a PDF is scanned?* It is rejected with "no extractable text"; OCR is not included.
