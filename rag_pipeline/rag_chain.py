"""RAG chain: retrieval -> prompt construction -> grounded generation."""
from __future__ import annotations

from typing import Any

from rag_pipeline.llm_generator import GeminiGenerator, get_llm_generator
from rag_pipeline.prompt_template import build_prompt
from rag_pipeline.retriever import Retriever, build_context


class RAGChain:
    def __init__(self, retriever: Retriever | None = None, llm: GeminiGenerator | None = None):
        self._retriever = retriever
        self._llm = llm

    @property
    def retriever(self) -> Retriever:
        if self._retriever is None:
            self._retriever = Retriever()
        return self._retriever

    @property
    def llm(self) -> GeminiGenerator:
        if self._llm is None:
            self._llm = get_llm_generator()
        return self._llm

    def retrieve(self, question: str, nlp_info: dict[str, Any], *, filters: dict[str, Any] | None = None,
                 top_k: int | None = None) -> list[dict[str, Any]]:
        return self.retriever.retrieve(
            question,
            normalized=nlp_info.get("normalized"),
            english_hint=(nlp_info.get("translation") or {}).get("english_hint"),
            romanized=nlp_info.get("romanized"),
            base_language=nlp_info.get("base_language") or "en",
            filters=filters,
            top_k=top_k,
        )

    def generate(self, question: str, nlp_info: dict[str, Any], records_context: str,
                 passages: list[dict[str, Any]], *, history: list[dict[str, str]] | None = None) -> dict[str, Any]:
        """Generate an LLM answer. Returns text=None when Gemini is unavailable or has no context."""
        if not records_context.strip() and not passages:
            return {"text": None, "provider": "none", "error": "No supporting context available; LLM call skipped.",
                    "latency_ms": 0}
        doc_context = build_context(passages)
        system_instruction, user_prompt = build_prompt(
            question, nlp_info, records_context, doc_context, passage_count=len(passages),
        )
        result = self.llm.generate(user_prompt, system_instruction)
        result["prompt_chars"] = len(user_prompt)
        return result


__all__ = ["RAGChain", "build_context"]
