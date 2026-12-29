"""Google Gemini generation via the official google-genai SDK.

If GEMINI_API_KEY is not configured, generation is skipped honestly and the
backend falls back to a deterministic, extractive answer builder that only
reports values found in retrieved documents / authorized database records.
"""
from __future__ import annotations

import logging
import time
from typing import Any

from backend.config import Config

logger = logging.getLogger(__name__)


class GeminiGenerator:
    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = (api_key if api_key is not None else Config.GEMINI_API_KEY or "").strip()
        self.model = (model or Config.GEMINI_MODEL or "gemini-2.5-flash").strip()
        self._client = None

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _get_client(self):
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def generate(self, prompt: str, system_instruction: str | None = None, *, temperature: float = 0.1,
                 max_output_tokens: int = 1200) -> dict[str, Any]:
        """Return {"text", "provider", "model", "error", "latency_ms"}."""
        if not self.is_configured:
            return {
                "text": None, "provider": "none", "model": self.model,
                "error": "GEMINI_API_KEY is not configured", "latency_ms": 0,
            }
        started = time.perf_counter()
        try:
            from google.genai import types

            client = self._get_client()
            config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            )
            response = client.models.generate_content(model=self.model, contents=prompt, config=config)
            text = (getattr(response, "text", None) or "").strip()
            latency_ms = int((time.perf_counter() - started) * 1000)
            if not text:
                return {
                    "text": None, "provider": "gemini", "model": self.model,
                    "error": "Gemini returned an empty response", "latency_ms": latency_ms,
                }
            return {"text": text, "provider": "gemini", "model": self.model, "error": None, "latency_ms": latency_ms}
        except Exception as exc:  # noqa: BLE001
            latency_ms = int((time.perf_counter() - started) * 1000)
            logger.warning("Gemini generation failed: %s: %s", type(exc).__name__, exc)
            return {
                "text": None, "provider": "gemini", "model": self.model,
                "error": f"{type(exc).__name__}: {str(exc)[:300]}", "latency_ms": latency_ms,
            }

    def status(self) -> dict[str, Any]:
        return {
            "configured": self.is_configured,
            "provider": "google-genai" if self.is_configured else "extractive_fallback",
            "model": self.model,
            "note": "Gemini generates grounded answers when GEMINI_API_KEY is set; otherwise a deterministic "
                    "extractive answer builder grounded in retrieved context is used.",
        }


_GLOBAL_GENERATOR: GeminiGenerator | None = None


def get_llm_generator() -> GeminiGenerator:
    global _GLOBAL_GENERATOR
    if _GLOBAL_GENERATOR is None:
        _GLOBAL_GENERATOR = GeminiGenerator()
    return _GLOBAL_GENERATOR


def set_llm_generator(generator: GeminiGenerator | None) -> None:
    global _GLOBAL_GENERATOR
    _GLOBAL_GENERATOR = generator


__all__ = ["GeminiGenerator", "get_llm_generator", "set_llm_generator"]
