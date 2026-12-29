"""Generate and execute the five evaluation notebooks in notebooks/.

    python scripts/build_notebooks.py            # build + execute (outputs saved in the notebooks)
    python scripts/build_notebooks.py --no-run   # build only

Every number shown in the notebooks is computed when they run; nothing is typed in by hand.
Notebook 05 reads data/evaluation/results/evaluation_report.json, so run
`python run.py evaluate` first.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parents[1]
NB_DIR = ROOT / "notebooks"

SETUP = '''import os, sys, logging, warnings
from pathlib import Path
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
os.chdir(ROOT); sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore"); logging.disable(logging.WARNING)
print("Project root:", ROOT)'''

APP = '''from backend.app import create_app
app = create_app()
ctx = app.app_context(); ctx.push()
print("Connected to:", app.config["SQLALCHEMY_DATABASE_URI"].rsplit("@", 1)[-1])'''


def nb(cells):
    book = new_notebook()
    book.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3 (project venv)", "language": "python"}
    book.cells = [new_markdown_cell(c[1]) if c[0] == "md" else new_code_cell(c[1]) for c in cells]
    return book


NOTEBOOKS = {
    "01_document_processing.ipynb": [
        ("md", "# 01 - Document processing\nPDF extraction -> cleaning -> chunking -> metadata, run on the fictional sample fee documents in `data/documents/samples/`."),
        ("code", SETUP),
        ("code", '''from rag_pipeline.document_loader import extract_pdf, extract_metadata_from_filename, compute_file_hash
from rag_pipeline.text_cleaner import clean_pages
from rag_pipeline.text_chunker import chunk_pages
import pandas as pd
pdfs = sorted((ROOT / "data/documents/samples").glob("*.pdf"))
print(len(pdfs), "sample PDFs")'''),
        ("md", "## Extraction statistics per document"),
        ("code", '''rows = []
for p in pdfs:
    ext = extract_pdf(p)
    cleaned = clean_pages(ext["pages"])
    chunks = chunk_pages(cleaned)
    meta = extract_metadata_from_filename(p.name)
    rows.append({"file": p.name, "pages": ext["page_count"], "raw_chars": ext["char_count"],
                 "clean_chars": sum(len(c["text"]) for c in cleaned), "chunks": len(chunks),
                 "mean_chunk_tokens": round(sum(c["token_count"] for c in chunks) / max(1, len(chunks)), 1),
                 "method": ext["extraction_method"], **meta, "sha256": compute_file_hash(p)[:12]})
df = pd.DataFrame(rows); df'''),
        ("md", "## What a chunk looks like"),
        ("code", '''ext = extract_pdf(pdfs[0]); chunks = chunk_pages(clean_pages(ext["pages"]))
for c in chunks[:2]:
    print(f"--- chunk {c['chunk_index']} (page {c['page_number']}, {c['token_count']} tokens) ---")
    print(c["text"][:500])'''),
        ("md", "## Indexed documents in PostgreSQL (what the running system actually serves)"),
        ("code", APP),
        ("code", '''from backend.database.models import Document
pd.DataFrame([{"id": d.id, "title": d.title, "status": d.status, "pages": d.page_count, "chunks": d.chunk_count,
               "category": d.category, "academic_year": d.academic_year} for d in Document.query.order_by(Document.id)])'''),
    ],
    "02_multilingual_tokenization.ipynb": [
        ("md", "# 02 - Multilingual processing and tokenisation\nDetection -> normalisation -> entity-preserving tokenisation -> English retrieval hint -> transliteration, for English, Telugu, Hindi, Tamil and code-mixed queries."),
        ("code", SETUP),
        ("code", '''from multilingual import process_query
import pandas as pd
queries = ["What is the hostel fee?", "హాస్టల్ ఫీజు ఎంత?", "मेरे बच्चे की कितनी फीस बाकी है?",
           "என் குழந்தையின் கட்டணம் எவ்வளவு நிலுவையில் உள்ளது?", "Hostel fee details cheppu.",
           "Total fees kitna hai?", "Tuition fee evlo?", "Roll 2300030001 paid Rs. 20,000 on 12/08/2026"]
rows = []
for q in queries:
    r = process_query(q)
    rows.append({"query": q, "language": r["language"], "base": r["base_language"], "code_mixed": r["is_code_mixed"],
                 "confidence": r["confidence"], "english_hint": r["english_hint"], "romanized": r["romanized"],
                 "entities": {k: v for k, v in r["entities"].items() if v}})
pd.set_option("display.max_colwidth", 60); pd.DataFrame(rows)'''),
        ("md", "## Word-level tokens with types (entities are kept whole)"),
        ("code", '''from multilingual.tokenizer import tokenize
for q in ["CSE semester 3 fee for 2026-2027 is ₹45,000", "parent@2300030002 hostel fee ₹30,000 బాకీ"]:
    print(q); print("   ", [(t["text"], t["type"]) for t in tokenize(q)])'''),
        ("md", "## Sub-word tokenisation by the bge-m3 (XLM-RoBERTa SentencePiece) tokenizer"),
        ("code", '''from transformers import AutoTokenizer
tok = AutoTokenizer.from_pretrained("BAAI/bge-m3")
for q in queries[:7]:
    pieces = tok.tokenize(q)
    print(f"{len(q.split()):>2} words -> {len(pieces):>2} subwords | {q}\\n      {pieces}")'''),
        ("md", "## Measured tokenisation quality (from the evaluation run)"),
        ("code", '''import json
rep = json.loads((ROOT / "data/evaluation/results/evaluation_report.json").read_text(encoding="utf-8"))
print("Entity preservation:", rep["tokenization"]["entity_preservation_percent"], "% of", rep["tokenization"]["entities_checked"])
pd.DataFrame(rep["tokenization"]["per_language"]).T'''),
    ],
    "03_embeddings.ipynb": [
        ("md", "# 03 - Multilingual embeddings (BAAI/bge-m3)\nDense 1024-d embeddings; checks that the same question in different languages lands close together."),
        ("code", SETUP),
        ("code", APP),
        ("code", '''import time, numpy as np, pandas as pd
from rag_pipeline.embedding_generator import get_embedding_generator
emb = get_embedding_generator(); t0 = time.perf_counter(); emb.load()
print(emb.model_info()); print(f"load time {time.perf_counter()-t0:.1f}s")'''),
        ("code", '''labels = ["English", "Telugu", "Hindi", "Tamil", "Code-mixed", "Unrelated (EN)", "Unrelated (TE)"]
texts = ["What is the hostel fee?", "హాస్టల్ ఫీజు ఎంత?", "हॉस्टल फीस कितनी है?", "விடுதி கட்டணம் எவ்வளவு?",
         "Hostel fee entha?", "When are hall tickets released?", "రీఫండ్ పాలసీ ఏమిటి?"]
t0 = time.perf_counter(); V = emb.encode(texts, use_cache=False); ms = (time.perf_counter()-t0)*1000/len(texts)
print("shape", V.shape, "| norms", np.round(np.linalg.norm(V, axis=1), 3), f"| {ms:.0f} ms/text")
pd.DataFrame(np.round(V @ V.T, 3), index=labels, columns=labels)'''),
        ("code", '''import matplotlib.pyplot as plt
S = V @ V.T
fig, ax = plt.subplots(figsize=(6, 5)); im = ax.imshow(S, vmin=0.3, vmax=1, cmap="Blues")
ax.set_xticks(range(len(labels)), labels, rotation=45, ha="right"); ax.set_yticks(range(len(labels)), labels)
for i in range(len(labels)):
    for j in range(len(labels)):
        ax.text(j, i, f"{S[i,j]:.2f}", ha="center", va="center", fontsize=7)
ax.set_title("Cosine similarity (computed above)"); fig.colorbar(im); plt.tight_layout(); plt.show()'''),
        ("md", "## FAISS index on disk"),
        ("code", '''from rag_pipeline.vector_store import get_vector_store
import json
store = get_vector_store()
print("index file:", store.index_path, "| vectors:", store.count)
print(json.loads((ROOT / "vector_db/metadata/index_meta.json").read_text()))'''),
    ],
    "04_rag_implementation.ipynb": [
        ("md", "# 04 - RAG pipeline end to end\nQuery -> multilingual processing -> FAISS retrieval with relevance guard -> prompt -> answer with sources. Uses the real index and the fictional demo student `2300030001`."),
        ("code", SETUP),
        ("code", APP),
        ("code", '''from multilingual import process_query
from backend.services.query_service import get_rag_chain, answer_query
from backend.database.models import StudentProfile
chain = get_rag_chain()
student = StudentProfile.query.filter_by(roll_number="2300030001").first()
print("LLM:", chain.llm.status())'''),
        ("md", "## Retrieval: top passages and scores"),
        ("code", '''for q in ["What is the late fee per day?", "హాస్టల్ ఫీజు ఎంత?", "What is the fee for the MBA program?"]:
    n = process_query(q)
    hits = chain.retriever.retrieve(q, normalized=n["normalized"], english_hint=n["english_hint"],
                                    romanized=n.get("romanized"), base_language=n["base_language"], top_k=3)
    print(f"\\nQ: {q}")
    if not hits: print("   (no passage passed the relevance guard -> system abstains)")
    for h in hits: print(f"   {h['score']:.3f}  {h['source_label']}: {h['content'][:90]}...")'''),
        ("md", "## The grounded prompt sent to Gemini (when GEMINI_API_KEY is set)"),
        ("code", '''from rag_pipeline.retriever import build_context
from rag_pipeline.prompt_template import build_prompt
q = "What is the late fee per day?"; n = process_query(q)
hits = chain.retriever.retrieve(q, normalized=n["normalized"], english_hint=n["english_hint"], base_language=n["base_language"])
system, user = build_prompt(q, n, "", build_context(hits), len(hits))
print(system[:1200]); print("..."); print(user[:800])'''),
        ("md", "## Full answers (records + documents, multilingual)"),
        ("code", '''for q in ["How much fee is pending?", "मेरी फीस कितनी बाकी है?", "Hostel fee details cheppu.",
          "What is the refund if I withdraw before classes start?", "What is the fee for the PhD program?"]:
    r = answer_query(student.user, q, student=student, log_query=False)
    print(f"\\nQ [{r['detected_language']}]: {q}\\n   mode={r['generation_mode']} records={r['records_used']} docs={r['documents_used']} {r['response_time_ms']}ms")
    print("   " + r["answer"].split("\\n")[0][:220])
    print("   sources:", [s.get("label") or s.get("detail") for s in r["sources"]])'''),
    ],
    "05_evaluation.ipynb": [
        ("md", "# 05 - Evaluation\nReads the report produced by `python run.py evaluate` (real model, real index, real DB). Charts are drawn only from those measured numbers.\n\n**Read the held-out (v2) section as the honest estimate**: the main set and held-out v1 were used while fixing bugs. The untuned first run of v2 is saved in `data/evaluation/results/evaluation_report_v2_first_run.md`."),
        ("code", SETUP),
        ("code", '''import json, pandas as pd
rep = json.loads((ROOT / "data/evaluation/results/evaluation_report.json").read_text(encoding="utf-8"))
print("generated:", rep["generated_at"]); print(rep["provenance"])
pd.Series(rep["headline"], name="value").to_frame()'''),
        ("md", "## Language detection"),
        ("code", '''ld = rep["language_detection"]
display(pd.DataFrame(ld["per_language"]).T)
print("held-out errors:", [(e["text"], e["predicted"]) for e in rep["heldout"]["language_detection"]["errors"]])'''),
        ("md", "## Retrieval (precision / recall / MRR)"),
        ("code", '''ret = rep["retrieval"]
display(pd.DataFrame(ret["per_language"]).T)
pd.DataFrame([{k: i.get(k) for k in ("id", "language", "query", "retrieved_documents", "precision", "recall", "reciprocal_rank", "abstained")} for i in rep["heldout"]["retrieval"]["items"]])'''),
        ("md", "## End-to-end answers - held-out set"),
        ("code", '''pd.DataFrame(rep["heldout"]["end_to_end"]["items"])[["id", "language", "expected_source", "used_source", "facts_present", "grounded", "response_ms"]]'''),
        ("md", "## Access control"),
        ("code", '''pd.DataFrame(rep["access_control"]["items"])'''),
        ("md", "## Charts (saved by the evaluation run)"),
        ("code", '''from IPython.display import Image, display
for name in ["language_detection_accuracy.png", "tokenizer_fertility.png", "cross_lingual_similarity.png",
             "retrieval_by_language.png", "answer_quality.png", "response_time_hist.png"]:
    p = ROOT / "data/evaluation/results" / name
    if p.exists(): display(Image(filename=str(p)))'''),
    ],
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-run", action="store_true")
    args = parser.parse_args()
    NB_DIR.mkdir(exist_ok=True)
    failed = []
    for name, cells in NOTEBOOKS.items():
        book = nb(cells)
        path = NB_DIR / name
        if not args.no_run:
            from nbclient import NotebookClient
            print(f"executing {name} ...", flush=True)
            try:
                NotebookClient(book, timeout=900, kernel_name="python3",
                               resources={"metadata": {"path": str(NB_DIR)}}).execute()
            except Exception as exc:  # noqa: BLE001
                failed.append(name)
                print(f"  FAILED: {type(exc).__name__}: {str(exc)[-600:]}")
        nbformat.write(book, path)
        print(f"  wrote {path.relative_to(ROOT)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
