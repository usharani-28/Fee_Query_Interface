"""Semantic retrieval over FAISS with metadata filtering and source attribution."""
from __future__ import annotations

import logging
import re
from typing import Any

import numpy as np

from backend.config import Config
from backend.database.db_connection import db
from backend.database.models import Document, DocumentChunk
from rag_pipeline.embedding_generator import EmbeddingGenerator, get_embedding_generator
from rag_pipeline.vector_store import VectorStore, get_vector_store

logger = logging.getLogger(__name__)


# Words too generic to prove that a retrieved passage is on-topic.
_GUARD_STOPWORDS = {
    "the", "and", "for", "are", "was", "were", "been", "being", "what", "which", "when", "where", "who",
    "whom", "whose", "why", "how", "much", "many", "is", "does", "did", "can", "could", "should", "would",
    "will", "shall", "may", "might", "must", "have", "has", "had", "not", "with", "from", "this", "that",
    "these", "those", "there", "here", "about", "into", "per", "please", "tell", "give", "show", "explain",
    "my", "our", "your", "his", "her", "their", "its", "you", "they", "we", "he", "she", "it", "me", "us",
    "any", "all", "some", "more", "most", "other", "than", "then", "also", "just", "only", "very", "if",
    "or", "of", "to", "in", "on", "for", "by", "at", "as", "an", "a", "be", "am", "do", "done",
    "detail", "details", "information", "info", "document", "documents", "available", "required",
    "fee", "fees", "amount", "amounts", "student", "students", "college", "institute", "academic",
    "year", "current", "apply", "applied", "get", "take",
}
# Romanized Telugu/Hindi/Tamil function words used in code-mixed questions
# ("late fee kitna hai?", "hostel fee entha?"). They never appear in English
# fee documents, so they must not count against lexical overlap.
_GUARD_STOPWORDS |= {
    "kitna", "kitni", "kitne", "hai", "hain", "kya", "kab", "kaise", "kaun", "mera", "meri", "mere", "batao",
    "bataiye", "chahiye", "wala", "wali", "baaki", "baki", "entha", "enta", "enti", "emiti", "cheppu", "cheppandi",
    "undi", "unnayi", "eppudu", "ekkada", "naa", "evlo", "evvalavu", "enna", "eppo", "sollu", "irukku", "venum",
}

# Every romanized Telugu/Hindi/Tamil word the detector knows is grammar or a question
# word, never document content - except real English fee words that also appear there.
def _romanized_function_words() -> set[str]:
    from multilingual.language_detector import ROMANIZED_LEXICON

    english_content = {"hostel", "bus", "exam", "semester", "first", "second", "third", "fourth", "year",
                       "total", "fee", "fees", "scholarship", "college", "student", "department", "canteen",
                       "late", "cheque", "deposit", "refund", "library", "transport"}
    return {w for words in ROMANIZED_LEXICON.values() for w in words if w.isascii()} - english_content


_GUARD_STOPWORDS |= _romanized_function_words()

# Degree programmes. If a question names one that a passage never mentions, the
# passage cannot answer it ("MBA fee?" must not be answered from a B.Tech brochure).
PROGRAM_ALIASES: dict[str, tuple[str, ...]] = {
    "mba": ("mba", "एमबीए", "ఎంబీఏ", "ఎంబిఎ", "எம்பிஏ"),
    "mca": ("mca", "एमसीए", "ఎంసీఏ", "எம்சிஏ"),
    "bba": ("bba", "बीबीए", "బీబీఏ"),
    "bca": ("bca", "बीसीए", "బీసీఏ"),
    "phd": ("phd", "ph.d", "पीएचडी", "పీహెచ్‌డీ", "పిహెచ్డి", "முனைவர்"),
    "mtech": ("mtech", "m.tech", "m tech", "एमटेक", "ఎంటెక్"),
    "btech": ("btech", "b.tech", "b tech", "बीटेक", "బీటెక్"),
    "mbbs": ("mbbs", "एमबीबीएस"),
    "bsc": ("bsc", "b.sc", "बीएससी"),
    "msc": ("msc", "m.sc", "एमएससी"),
    "bcom": ("bcom", "b.com", "बीकॉम"),
    "llb": ("llb", "एलएलबी"),
    "diploma": ("diploma", "डिप्लोमा", "డిప్లొమా"),
}


def _programs_in(text: str) -> set[str]:
    low = (text or "").lower()
    found = set()
    for code, aliases in PROGRAM_ALIASES.items():
        for alias in aliases:
            if alias.isascii():
                if re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", low):
                    found.add(code)
                    break
            elif alias in low:
                found.add(code)
                break
    return found


def program_mismatch(query: str, english_hint: str | None, document, content: str) -> bool:
    """True when the query names a programme that neither the passage nor its document mentions."""
    asked = _programs_in(f"{query or ''} {english_hint or ''}")
    if not asked:
        return False
    available = _programs_in(" ".join(str(x or "") for x in (
        content, getattr(document, "title", ""), getattr(document, "filename", ""),
    )))
    return not (asked & available)


# Title/category words that do not identify a policy topic on their own.
_GENERIC_TOPIC_WORDS = {"policy", "policies", "rule", "rules", "guideline", "guidelines", "circular"}


def _query_content_terms(query: str, english_hint: str | None = None) -> list[str]:
    text = f"{query or ''} {english_hint or ''}".lower()
    words = re.findall(r"[a-z]{3,}", text)
    return [w for w in dict.fromkeys(words) if w not in _GUARD_STOPWORDS][:12]


def _term_in_text(term: str, text_lower: str) -> bool:
    if len(term) <= 4:
        return re.search(rf"\b{re.escape(term)}s?\b", text_lower) is not None
    return re.search(rf"\b{re.escape(term[:max(4, len(term) - 3)])}", text_lower) is not None


def passes_relevance_guard(query: str, english_hint: str | None, score: float, document, content: str) -> bool:
    """Semantic score + lexical confirmation.

    bge-m3 gives non-trivial cosine similarity (~0.35-0.45) even to unrelated
    text, so a bare threshold lets unrelated questions quote random passages.
    Strong semantic matches pass directly; weaker matches must share enough
    content terms with the passage. For 'X policy' questions, a weak match also
    needs X to appear in the document title/category (not just incidentally).
    """
    if program_mismatch(query, english_hint, document, content):
        return False
    strong_score = float(Config.RAG_STRONG_SCORE)
    terms = _query_content_terms(query, english_hint)
    content_low = (content or "").lower()
    hits = sum(1 for term in terms if _term_in_text(term, content_low))
    if score >= strong_score:
        # A high cosine score alone is not proof: "campus gym membership fee?" scores
        # 0.59 against the lab-fee passage while sharing none of its content words.
        return hits > 0 or not terms
    if not terms:
        return False
    required = max(1, (len(terms) * 3 + 4) // 5)  # ceil(60% of query terms)
    if hits < required:
        return False
    # "what is the X policy" must find X in the document title/category/metadata
    # unless the semantic score is already strong.
    if any(term in _GENERIC_TOPIC_WORDS for term in terms):
        substantive = [t for t in terms if t not in _GENERIC_TOPIC_WORDS]
        if substantive:
            meta = " ".join(str(x or "") for x in (
                getattr(document, "title", ""), getattr(document, "category", ""),
                getattr(document, "filename", ""), getattr(document, "subject", ""),
            )).lower()
            if not any(_term_in_text(term, meta) for term in substantive):
                return False
    return True


class Retriever:
    def __init__(self, embedding_generator: EmbeddingGenerator | None = None, vector_store: VectorStore | None = None):
        self._embedding_generator = embedding_generator
        self._vector_store = vector_store
        self.last_error: str | None = None

    @property
    def embedding_generator(self) -> EmbeddingGenerator:
        return self._embedding_generator or get_embedding_generator()

    @property
    def vector_store(self) -> VectorStore:
        return self._vector_store or get_vector_store()

    # ------------------------------------------------------------------ query embedding
    def build_query_variants(self, query: str, *, normalized: str | None = None, english_hint: str | None = None,
                             romanized: str | None = None, base_language: str = "en") -> list[str]:
        variants: list[str] = []
        for text in (normalized or query, query):
            text = (text or "").strip()
            if text and text not in variants:
                variants.append(text)
        hint = (english_hint or "").strip()
        if hint and hint.lower() != (normalized or query).strip().lower() and hint not in variants:
            variants.append(hint)
        rom = (romanized or "").strip()
        if base_language != "en" and rom and rom.lower() not in {v.lower() for v in variants}:
            variants.append(rom)
        return variants

    def embed_query_variants(self, variants: list[str]) -> np.ndarray:
        """Average the L2-normalised embeddings of the variants (then re-normalise)."""
        matrix = self.embedding_generator.encode(variants)
        if matrix.shape[0] == 1:
            return matrix[0]
        pooled = np.mean(matrix, axis=0)
        norm = np.linalg.norm(pooled)
        if norm > 0:
            pooled = pooled / norm
        return pooled.astype(np.float32)

    # ------------------------------------------------------------------ retrieve
    def retrieve(self, query: str, *, normalized: str | None = None, english_hint: str | None = None,
                 romanized: str | None = None, base_language: str = "en", top_k: int | None = None,
                 min_score: float | None = None, filters: dict[str, Any] | None = None,
                 use_cache_variants: bool = True, apply_relevance: bool = True) -> list[dict[str, Any]]:
        """Return top-k relevant chunks above the similarity threshold.

        Filters (metadata): academic_year, department, category, document_ids.
        General documents with NULL academic_year / department remain eligible.
        """
        self.last_error = None
        top_k = int(top_k or Config.RAG_TOP_K)
        min_score = float(Config.RAG_MIN_SCORE if min_score is None else min_score)
        filters = filters or {}

        store = self.vector_store
        if not store.index_path.exists():
            return []

        if use_cache_variants:
            variants = self.build_query_variants(query, normalized=normalized, english_hint=english_hint,
                                                 romanized=romanized, base_language=base_language)
        else:
            variants = [query]
        if not variants:
            return []

        try:
            query_vector = self.embed_query_variants(variants)
            search_k = max(top_k * 6, 30)
            hits = store.search(query_vector, search_k)
        except Exception as exc:  # noqa: BLE001
            self.last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("Retrieval failed: %s", self.last_error)
            return []

        if not hits:
            return []
        score_by_id = {chunk_id: float(score) for chunk_id, score in hits}
        chunk_ids = list(score_by_id.keys())
        rows = (
            db.session.query(DocumentChunk, Document)
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(DocumentChunk.id.in_(chunk_ids), Document.status == "processed")
            .all()
        )

        candidates: list[dict[str, Any]] = []
        docs_by_chunk: dict[int, Document] = {}
        for chunk, document in rows:
            if not self._passes_filters(document, filters):
                continue
            score = score_by_id.get(chunk.id, 0.0)
            if score < min_score:
                continue
            docs_by_chunk[chunk.id] = document
            candidates.append({
                "chunk_id": chunk.id,
                "document_id": document.id,
                "document_title": document.title,
                "filename": document.filename,
                "category": document.category,
                "academic_year": document.academic_year,
                "department": document.department,
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "score": round(float(score), 4),
                "source_label": f"{document.title}" + (f" (page {chunk.page_number})" if chunk.page_number else ""),
                "source_type": "document",
            })
        candidates.sort(key=lambda item: item["score"], reverse=True)
        results = [
            item for item in candidates
            if not apply_relevance or passes_relevance_guard(
                query, english_hint, item["score"], docs_by_chunk[item["chunk_id"]], item["content"]
            )
        ]
        results.sort(key=lambda item: item["score"], reverse=True)
        return results[:top_k]

    @staticmethod
    def _passes_filters(document: Document, filters: dict[str, Any]) -> bool:
        if not filters:
            return True
        academic_year = filters.get("academic_year")
        if academic_year and document.academic_year and document.academic_year != academic_year:
            return False
        department = filters.get("department")
        if department and document.department and document.department.lower() != str(department).lower():
            return False
        category = filters.get("category")
        if category and document.category != category:
            return False
        document_ids = filters.get("document_ids")
        if document_ids is not None and document.id not in set(document_ids):
            return False
        return True

    def retrieve_for_document(self, document_id: int, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        return self.retrieve(query, top_k=top_k, filters={"document_ids": [document_id]}, min_score=-1.0,
                             apply_relevance=False)


def build_context(passages: list[dict[str, Any]], max_chars: int = 5000) -> str:
    """Format retrieved passages into a prompt context block with source labels."""
    parts: list[str] = []
    used = 0
    for i, p in enumerate(passages, start=1):
        page = f", page {p.get('page_number')}" if p.get("page_number") else ""
        header = f"[Source D{i}] {p.get('document_title')} (file: {p.get('filename')}{page}; category: {p.get('category')}; similarity: {p.get('score')})"
        body = (p.get("content") or "").strip()
        block = f"{header}\n{body}"
        if used + len(block) > max_chars and parts:
            break
        parts.append(block)
        used += len(block)
    return "\n\n".join(parts)


__all__ = ["Retriever", "build_context"]
