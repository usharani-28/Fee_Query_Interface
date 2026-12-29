"""Query orchestration: multilingual NLP -> authorized records + FAISS retrieval -> grounded answer.

Pipeline per question:
  1. Multilingual pre-processing (detect, normalize, tokenize, entity extraction,
     term-level English hint, romanization)  ->  multilingual.process_query
  2. Intent detection (personal fee intent vs. policy/document intent)
  3. For an authorized student context: load PostgreSQL fee records and build a
     factual records context. Never loads any other student's rows.
  4. If the question needs policy/document support, run FAISS retrieval over
     processed institutional documents (filtered by academic year where relevant).
  5. If Gemini is configured and there is context, ask Gemini to write the final
     grounded answer. Otherwise build the deterministic extractive answer.
  6. Log the query (with detected language, sources, grounded flag, latency) for analytics.
"""
from __future__ import annotations

import logging
import time
from decimal import Decimal
from typing import Any

from backend.database.db_connection import db
from backend.database.models import QueryLog
from backend.services.fee_service import PAID_STATUSES, compute_fee_summary, get_student_payments
from backend.services.response_service import (
    answer_template, build_docs_answer, build_docs_sources, build_records_answer,
    build_records_context, build_records_source, detect_intents, not_found_text,
    suggested_questions,
)
from multilingual import process_query
from rag_pipeline.rag_chain import RAGChain

logger = logging.getLogger(__name__)

_RAG_CHAIN: RAGChain | None = None


def get_rag_chain() -> RAGChain:
    global _RAG_CHAIN
    if _RAG_CHAIN is None:
        _RAG_CHAIN = RAGChain()
    return _RAG_CHAIN


def set_rag_chain(chain: RAGChain | None) -> None:
    """Testing hook to inject a RAG chain (e.g. with a fake embedding generator)."""
    global _RAG_CHAIN
    _RAG_CHAIN = chain


def _language_summary(nlp: dict[str, Any]) -> dict[str, Any]:
    detection = nlp["detection"]
    return {
        "language": detection["language"],
        "base_language": detection["base_language"],
        "label": detection["label"],
        "name": detection["name"],
        "native_name": detection["native_name"],
        "script": detection["script"],
        "confidence": detection["confidence"],
        "is_code_mixed": detection["is_code_mixed"],
        "is_romanized": detection["is_romanized"],
        "mixed_languages": detection.get("mixed_languages", []),
        "response_language_name": detection["response_language_name"],
    }


def _should_retrieve_documents(intents: dict[str, Any], summary: dict[str, Any] | None) -> bool:
    if intents.get("greeting") or intents.get("thanks"):
        return False
    if intents.get("docs"):
        return True
    if not intents.get("records"):
        return True  # unknown / general question: try documents, else "not found"
    if summary is None:
        return True  # no authorized student context for a personal-style question
    if intents.get("categories"):
        if not summary.get("has_fee_structure"):
            return False
        available = {
            (c.get("category_code") or "").lower()
            for c in summary.get("categories", [])
        }
        if not any(code in available for code in intents["categories"]):
            return True
    return False


def _build_sources(records_used: bool, summary: dict[str, Any] | None, language: str,
                   used_passages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = []
    if records_used and summary is not None:
        sources.append(build_records_source(summary, language))
    sources.extend(build_docs_sources(used_passages))
    return sources


def _retrieval_scores(passages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "chunk_id": p.get("chunk_id"), "document_id": p.get("document_id"),
            "document_title": p.get("document_title"), "page_number": p.get("page_number"),
            "category": p.get("category"), "score": p.get("score"),
        }
        for p in passages
    ]


def answer_query(user, question: str, *, student=None, session_id: int | None = None,
                 log_query: bool = True) -> dict[str, Any]:
    """Answer a fee question for the authenticated user (student/parent scope enforced by caller)."""
    started = time.perf_counter()
    question = (question or "").strip()
    if not question:
        raise ValueError("Question must not be empty.")

    # 1. Multilingual NLP
    nlp = process_query(question)
    language = nlp["language"]
    base_language = nlp["base_language"]

    # 2. Intents
    intents = detect_intents(question, nlp, student)

    chain = get_rag_chain()
    retrieval_error: str | None = None
    passages: list[dict[str, Any]] = []
    summary: dict[str, Any] | None = None
    payments: list[Any] = []
    records_context = ""

    # 3. Authorized student records (only for the student resolved by access control)
    use_records = bool(intents.get("records")) and not intents.get("other_department")
    if student is not None:
        summary = compute_fee_summary(student)
        all_payments = get_student_payments(student.id)
        payments = [p for p in all_payments if p.status in PAID_STATUSES]
        if use_records:
            records_context = build_records_context(summary, payments)

    # 4. Document retrieval when relevant
    if _should_retrieve_documents(intents, summary):
        filters = {"academic_year": student.academic_year} if student is not None else None
        try:
            passages = chain.retrieve(question, nlp, filters=filters)
        except Exception as exc:  # noqa: BLE001
            retrieval_error = f"{type(exc).__name__}: {str(exc)[:200]}"
            logger.warning("Document retrieval error: %s", retrieval_error)
            passages = []
        if chain.retriever.last_error and not retrieval_error:
            retrieval_error = chain.retriever.last_error

    # 5. Generation
    greeting_or_thanks = bool(intents.get("greeting") or intents.get("thanks"))
    llm_result: dict[str, Any] | None = None
    llm = chain.llm
    if not greeting_or_thanks and getattr(llm, "is_configured", False) and (records_context or passages):
        try:
            llm_result = chain.generate(question, nlp, records_context, passages)
        except Exception as exc:  # noqa: BLE001
            llm_result = {"text": None, "provider": "gemini", "error": f"{type(exc).__name__}: {str(exc)[:200]}"}

    llm_error = llm_result.get("error") if llm_result else None
    records_used = False
    used_passages: list[dict[str, Any]] = []
    fallback_kind: str | None = None

    if llm_result and (llm_result.get("text") or "").strip():
        answer = llm_result["text"].strip()
        provider = "gemini"
        grounded = True
        records_used = bool(records_context)
        used_passages = passages
    else:
        # Deterministic grounded extractive fallback
        parts: list[str] = []
        if intents.get("greeting"):
            answer = answer_template("greeting", base_language)
            provider = "template"
            grounded = True
            fallback_kind = "greeting"
        elif intents.get("thanks"):
            answer = answer_template("thanks", base_language)
            provider = "template"
            grounded = True
            fallback_kind = "thanks"
        else:
            provider = "extractive_fallback"
            if use_records and summary is not None:
                records_answer = build_records_answer(summary, intents, base_language, payments)
                if records_answer:
                    parts.append(records_answer["text"])
                    records_used = bool(records_answer.get("records_used"))
                    fallback_kind = records_answer.get("kind")
            wants_docs = bool(intents.get("docs") or intents.get("other_department")) or not parts
            docs_answer = None
            if wants_docs and passages:
                docs_answer = build_docs_answer(passages, base_language, intents.get("query_terms"),
                                                query_text=nlp.get("english_hint") or question)
                if docs_answer:
                    parts.append(docs_answer["text"])
                    used_passages = docs_answer["used_passages"]
                    fallback_kind = "documents" if not parts[:-1] else "records_and_documents"
            if parts:
                answer = "\n\n".join(parts)
                grounded = True
            else:
                answer = not_found_text(base_language)
                grounded = True
                records_used = False
                used_passages = []
                fallback_kind = "not_found"

    sources = _build_sources(records_used, summary, base_language, used_passages) if not greeting_or_thanks else []
    retrieval_scores = _retrieval_scores(passages)
    response_time_ms = int((time.perf_counter() - started) * 1000)

    generation_mode = "gemini_grounded" if provider == "gemini" else (
        "localized_template" if provider == "template" else "extractive_fallback"
    )
    language_info = _language_summary(nlp)
    intents_public = {k: v for k, v in intents.items() if k != "query_terms"}

    result: dict[str, Any] = {
        "answer": answer,
        "language": language,
        "base_language": base_language,
        "detected_language": nlp["detection"]["label"],
        "detection": language_info,
        "intents": intents_public,
        "sources": sources,
        "grounded": bool(grounded),
        "provider": provider,
        "generation_mode": generation_mode,
        "llm_error": llm_error,
        "retrieval_error": retrieval_error,
        "retrieval_scores": retrieval_scores,
        "records_used": bool(records_used),
        "documents_used": bool(used_passages),
        "fallback_kind": fallback_kind,
        "response_time_ms": response_time_ms,
        "suggested_questions": suggested_questions(base_language),
        "nlp": {
            "normalized": nlp["normalized"],
            "tokens": nlp["tokens"],
            "entities": nlp["entities"],
            "english_hint": nlp["english_hint"],
            "is_code_mixed": nlp["is_code_mixed"],
            "confidence": nlp["confidence"],
        },
    }

    if log_query:
        _log_query(user, session_id, question, nlp, result)

    return result


def _log_query(user, session_id: int | None, question: str, nlp: dict[str, Any], result: dict[str, Any]) -> None:
    try:
        from backend.database.models import User

        user_id = None
        role = "system"
        if user is not None and isinstance(user, User):
            user_id = user.id
            role = user.role_name
        log = QueryLog(
            user_id=user_id,
            role=role,
            session_id=session_id,
            query_text=question[:4000],
            detected_language=result["language"],
            language_confidence=float(nlp["confidence"] or 0.0),
            is_code_mixed=bool(nlp["is_code_mixed"]),
            normalized_query=nlp["normalized"][:2000],
            tokens=nlp["tokens"][:120],
            answer=result["answer"][:8000],
            sources=result["sources"],
            retrieval_scores=result["retrieval_scores"],
            grounded=bool(result["grounded"]),
            response_time_ms=int(result["response_time_ms"]),
            llm_provider=result["provider"],
        )
        db.session.add(log)
        db.session.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not write query log: %s", exc)
        try:
            db.session.rollback()
        except Exception:  # noqa: BLE001
            pass


__all__ = ["answer_query", "get_rag_chain", "set_rag_chain"]
