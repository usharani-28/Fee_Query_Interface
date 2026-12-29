"""Multilingual embedding generation with BAAI/bge-m3 (lazy-loaded, cached).

- Primary model: BAAI/bge-m3 (1024-dim, multilingual, strong on Indic languages
  and code-mixed text). Loaded once per process from the local Hugging Face cache.
- Fallback model (only if bge-m3 cannot be loaded): the configured sentence-transformers
  multilingual model. The active model is always reported honestly via model_info().
- Embeddings are cached in memory and on disk, keyed by model name + SHA-256 of text,
  so identical text is never embedded twice.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from backend.config import Config

logger = logging.getLogger(__name__)

_MEMORY_CACHE_LIMIT = 2048


class EmbeddingError(RuntimeError):
    pass


class EmbeddingGenerator:
    def __init__(self, model_name: str | None = None, fallback_model_name: str | None = None,
                 device: str | None = None, cache_dir: str | Path | None = None):
        self.primary_model_name = model_name or Config.EMBEDDING_MODEL
        self.fallback_model_name = fallback_model_name or Config.EMBEDDING_FALLBACK_MODEL
        self.device = device or Config.EMBEDDING_DEVICE or "cpu"
        self.cache_dir = Path(cache_dir) if cache_dir else Config.VECTOR_META_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._disk_cache_path = self.cache_dir / "embedding_cache.json"

        self._lock = threading.RLock()
        self._model = None
        self._active_model_name: str | None = None
        self._dim: int | None = None
        self._using_fallback = False
        self._load_error_primary: str | None = None

        self._memory_cache: OrderedDict[str, list[float]] = OrderedDict()
        self._disk_cache: dict[str, list[float]] = {}
        self._disk_cache_dirty = False
        self._disk_cache_loaded = False
        self.embedding_calls = 0
        self.embedded_texts = 0
        self.cache_hits = 0
        self.model_load_seconds: float | None = None

    # ------------------------------------------------------------------ load
    def _load_model(self, name: str):
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(name, device=self.device)
        # bge-m3 supports long context; 512 tokens balances quality and CPU latency.
        model.max_seq_length = 512
        return model

    def load(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            import time

            started = time.perf_counter()
            try:
                self._model = self._load_model(self.primary_model_name)
                self._active_model_name = self.primary_model_name
            except Exception as primary_error:  # noqa: BLE001
                self._load_error_primary = f"{type(primary_error).__name__}: {primary_error}"
                logger.warning("Primary embedding model %s failed to load (%s); trying fallback %s",
                               self.primary_model_name, self._load_error_primary, self.fallback_model_name)
                if not self.fallback_model_name or self.fallback_model_name == self.primary_model_name:
                    raise EmbeddingError(f"Embedding model could not be loaded: {self._load_error_primary}")
                try:
                    self._model = self._load_model(self.fallback_model_name)
                    self._active_model_name = self.fallback_model_name
                    self._using_fallback = True
                except Exception as fallback_error:  # noqa: BLE001
                    raise EmbeddingError(
                        f"Neither {self.primary_model_name} nor fallback {self.fallback_model_name} could be loaded. "
                        f"Primary error: {self._load_error_primary}. Fallback error: {fallback_error}"
                    ) from fallback_error
            dim = self._model.get_sentence_embedding_dimension()
            self._dim = int(dim) if dim else None
            self.model_load_seconds = round(time.perf_counter() - started, 2)
            logger.info("Embedding model ready: %s (dim=%s, fallback=%s, %.1fs)",
                        self._active_model_name, self._dim, self._using_fallback, self.model_load_seconds)

    # ------------------------------------------------------------------ cache
    def _cache_key(self, text: str) -> str:
        return hashlib.sha256(f"{self.model_name}::{text}".encode("utf-8")).hexdigest()

    def _load_disk_cache(self) -> None:
        if self._disk_cache_loaded:
            return
        self._disk_cache_loaded = True
        if self._disk_cache_path.exists():
            try:
                data = json.loads(self._disk_cache_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self._disk_cache = data
            except Exception as exc:  # noqa: BLE001
                logger.warning("Ignoring unreadable embedding cache: %s", exc)
                self._disk_cache = {}

    def _persist_disk_cache(self) -> None:
        if not self._disk_cache_dirty:
            return
        try:
            tmp = self._disk_cache_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self._disk_cache), encoding="utf-8")
            tmp.replace(self._disk_cache_path)
            self._disk_cache_dirty = False
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not persist embedding cache: %s", exc)

    def clear_memory_cache(self) -> None:
        with self._lock:
            self._memory_cache.clear()

    # ------------------------------------------------------------------ encode
    def encode(self, texts: str | Iterable[str], *, batch_size: int = 16,
               normalize_embeddings: bool = True, use_cache: bool = True) -> np.ndarray:
        """Encode texts into L2-normalised float32 embeddings."""
        single = isinstance(texts, str)
        items = [texts] if single else [str(t) for t in texts]
        if not items:
            self.load()
            return np.zeros((0, int(self._dim or 0)), dtype=np.float32)
        self.load()
        with self._lock:
            self._load_disk_cache()
            if use_cache:
                keys = [self._cache_key(t) for t in items]
            else:
                keys = [None] * len(items)

            results: list[np.ndarray | None] = [None] * len(items)
            missing_indices: list[int] = []
            for i, key in enumerate(keys):
                vec = None
                if key is not None:
                    cached = self._memory_cache.get(key)
                    if cached is None:
                        cached = self._disk_cache.get(key)
                        if cached is not None:
                            self._memory_cache[key] = cached
                    if cached is not None:
                        vec = np.asarray(cached, dtype=np.float32)
                        self.cache_hits += 1
                if vec is None:
                    missing_indices.append(i)
                else:
                    results[i] = vec

            if missing_indices:
                missing_texts = [items[i] for i in missing_indices]
                self.embedding_calls += 1
                self.embedded_texts += len(missing_texts)
                vectors = self._model.encode(
                    missing_texts, batch_size=batch_size, normalize_embeddings=normalize_embeddings,
                    show_progress_bar=False, convert_to_numpy=True,
                )
                vectors = np.asarray(vectors, dtype=np.float32)
                if normalize_embeddings:
                    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
                    vectors = vectors / np.clip(norms, 1e-12, None)
                for pos, idx in enumerate(missing_indices):
                    vec = vectors[pos]
                    if normalize_embeddings:
                        norm = float(np.linalg.norm(vec))
                        if norm > 0:
                            vec = vec / norm
                    results[idx] = vec.astype(np.float32)
                    key = keys[idx]
                    if key is not None:
                        as_list = [round(float(x), 7) for x in vec.tolist()]
                        self._memory_cache[key] = as_list
                        self._disk_cache[key] = as_list
                        self._disk_cache_dirty = True
                        while len(self._memory_cache) > _MEMORY_CACHE_LIMIT:
                            self._memory_cache.popitem(last=False)
                self._persist_disk_cache()

            all_vectors = np.vstack([r for r in results if r is not None]).astype(np.float32)
        return all_vectors[0] if single else all_vectors

    # ------------------------------------------------------------------ info
    @property
    def model_name(self) -> str:
        return self._active_model_name or self.primary_model_name

    @property
    def dim(self) -> int | None:
        return self._dim

    @property
    def using_fallback(self) -> bool:
        return self._using_fallback

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def model_info(self) -> dict[str, Any]:
        return {
            "model_name": self.model_name,
            "primary_model": self.primary_model_name,
            "fallback_model": self.fallback_model_name,
            "using_fallback": self._using_fallback,
            "primary_load_error": self._load_error_primary,
            "dimension": self._dim,
            "device": self.device,
            "loaded": self.is_loaded,
            "model_load_seconds": self.model_load_seconds,
            "embedding_calls": self.embedding_calls,
            "embedded_texts": self.embedded_texts,
            "cache_hits": self.cache_hits,
            "note": "BAAI/bge-m3 dense embeddings, L2-normalised; inner product = cosine similarity."
                    if not self._using_fallback else
                    "bge-m3 unavailable; using configured fallback multilingual model.",
        }


_GLOBAL_GENERATOR: EmbeddingGenerator | None = None
_GLOBAL_LOCK = threading.Lock()


def get_embedding_generator() -> EmbeddingGenerator:
    global _GLOBAL_GENERATOR
    with _GLOBAL_LOCK:
        if _GLOBAL_GENERATOR is None:
            _GLOBAL_GENERATOR = EmbeddingGenerator()
        return _GLOBAL_GENERATOR


def set_embedding_generator(generator: EmbeddingGenerator | None) -> None:
    """Testing hook: replace the process-wide generator."""
    global _GLOBAL_GENERATOR
    with _GLOBAL_LOCK:
        _GLOBAL_GENERATOR = generator


__all__ = ["EmbeddingGenerator", "EmbeddingError", "get_embedding_generator", "set_embedding_generator"]
