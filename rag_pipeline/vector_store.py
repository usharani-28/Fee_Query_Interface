"""Persistent FAISS vector store.

Layout:
  vector_db/faiss_index/faiss.index        - FAISS IndexIDMap2(IndexFlatIP) persisted with faiss.write_index
  vector_db/metadata/index_meta.json       - model name, dimension, vector count, timestamp

FAISS IDs are document_chunks.id, so deleting a document removes vectors by ID
(index.remove_ids) and retrieval can never return deleted chunks.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import faiss
import numpy as np

from backend.config import Config

logger = logging.getLogger(__name__)


class VectorStoreError(RuntimeError):
    pass


class VectorStore:
    def __init__(self, index_dir: str | Path | None = None, meta_dir: str | Path | None = None,
                 embedding_model: str | None = None):
        self.index_dir = Path(index_dir) if index_dir else Config.VECTOR_DIR
        self.meta_dir = Path(meta_dir) if meta_dir else Config.VECTOR_META_DIR
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.meta_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.index_dir / "faiss.index"
        self.meta_path = self.meta_dir / "index_meta.json"
        self.embedding_model = embedding_model or Config.EMBEDDING_MODEL
        self._lock = threading.RLock()
        self._index: faiss.Index | None = None
        self._loaded_signature: tuple[float, int] | None = None

    # ------------------------------------------------------------------ io
    def _read_meta(self) -> dict[str, Any]:
        if self.meta_path.exists():
            try:
                return json.loads(self.meta_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                return {}
        return {}

    def _write_meta(self, extra: dict[str, Any] | None = None) -> None:
        meta = {
            "embedding_model": self.embedding_model,
            "dimension": self.dimension,
            "vector_count": self.count,
            "index_type": "IndexIDMap2(IndexFlatIP)",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        if extra:
            meta.update(extra)
        tmp = self.meta_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        os.replace(tmp, self.meta_path)

    def save(self, extra_meta: dict[str, Any] | None = None) -> None:
        with self._lock:
            if self._index is None:
                return
            tmp = self.index_path.with_name(self.index_path.name + ".tmp")
            faiss.write_index(self._index, str(tmp))
            os.replace(tmp, self.index_path)
            self._write_meta(extra_meta)
            if self.index_path.exists():
                stat = self.index_path.stat()
                self._loaded_signature = (stat.st_mtime, stat.st_size)

    # ------------------------------------------------------------------ load
    def _new_index(self, dim: int) -> faiss.Index:
        base = faiss.IndexFlatIP(dim)
        return faiss.IndexIDMap2(base)

    def load(self, dim: int | None = None) -> faiss.Index:
        """Load the persisted index (reloading when the file changes on disk)."""
        with self._lock:
            if self.index_path.exists():
                stat = self.index_path.stat()
                signature = (stat.st_mtime, stat.st_size)
                if self._index is not None and self._loaded_signature == signature:
                    return self._index
                try:
                    index = faiss.read_index(str(self.index_path))
                    self._index = index
                    self._loaded_signature = signature
                    return index
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Failed to read FAISS index (%s); starting fresh.", exc)
            if self._index is None:
                if dim is None:
                    dim = int(self._read_meta().get("dimension") or 0)
                if dim:
                    self._index = self._new_index(dim)
                else:
                    raise VectorStoreError(
                        "FAISS index is empty and its dimension is unknown. Process at least one document first."
                    )
            return self._index

    def reset(self, dim: int, embedding_model: str | None = None) -> None:
        with self._lock:
            if embedding_model:
                self.embedding_model = embedding_model
            self._index = self._new_index(int(dim))
            self.save()

    # ------------------------------------------------------------------ properties
    @property
    def dimension(self) -> int | None:
        try:
            return int(self._index.d) if self._index is not None else None
        except Exception:  # noqa: BLE001
            return None

    @property
    def count(self) -> int:
        try:
            return int(self._index.ntotal) if self._index is not None else 0
        except Exception:  # noqa: BLE001
            return 0

    def status(self) -> dict[str, Any]:
        index_exists = self.index_path.exists()
        meta = self._read_meta()
        return {
            "index_path": str(self.index_path),
            "index_exists": index_exists,
            "index_size_bytes": self.index_path.stat().st_size if index_exists else 0,
            "has_index": index_exists,
            "meta": meta,
        }

    # ------------------------------------------------------------------ mutations
    def add(self, ids: Iterable[int], vectors: np.ndarray) -> int:
        ids_list = [int(i) for i in ids]
        vectors = np.asarray(vectors, dtype=np.float32)
        if vectors.ndim == 1:
            vectors = vectors.reshape(1, -1)
        if len(ids_list) != vectors.shape[0]:
            raise VectorStoreError("ids and vectors length mismatch.")
        if not ids_list:
            return 0
        with self._lock:
            index = self._index if self._index is not None else None
            if index is None:
                if self.index_path.exists():
                    index = self.load(vectors.shape[1])
                else:
                    self._index = self._new_index(vectors.shape[1])
                    index = self._index
            if index.d != vectors.shape[1]:
                raise VectorStoreError(
                    f"Embedding dimension mismatch: index has {index.d}, vectors have {vectors.shape[1]}."
                )
            vectors = np.ascontiguousarray(vectors, dtype=np.float32)
            id_array = np.asarray(ids_list, dtype=np.int64)
            index.add_with_ids(vectors, id_array)
            self.save()
            return len(ids_list)

    def remove(self, ids: Iterable[int]) -> int:
        ids_list = [int(i) for i in ids]
        if not ids_list or not self.index_path.exists():
            return 0
        with self._lock:
            index = self.load()
            id_array = np.asarray(ids_list, dtype=np.int64)
            try:
                removed = int(index.remove_ids(id_array))
            except Exception as exc:  # noqa: BLE001
                logger.warning("FAISS remove_ids failed (%s); caller should rebuild the index.", exc)
                return 0
            self.save()
            return removed

    def search(self, query_vector: np.ndarray, k: int) -> list[tuple[int, float]]:
        if not self.index_path.exists():
            return []
        vector = np.asarray(query_vector, dtype=np.float32).reshape(1, -1)
        with self._lock:
            index = self.load(int(vector.shape[1]))
            if index.ntotal == 0:
                return []
            if getattr(index, "d", vector.shape[1]) != vector.shape[1]:
                raise VectorStoreError(
                    f"Query embedding dimension {vector.shape[1]} does not match index dimension {index.d}. "
                    "The index may have been built with a different embedding model - rebuild the index."
                )
            k = max(1, min(int(k), int(index.ntotal)))
            distances, ids = index.search(np.ascontiguousarray(vector), k)
        hits: list[tuple[int, float]] = []
        for idx, dist in zip(ids[0].tolist(), distances[0].tolist()):
            if idx == -1:
                continue
            hits.append((int(idx), float(dist)))
        return hits


_GLOBAL_STORE: VectorStore | None = None
_STORE_LOCK = threading.Lock()


def get_vector_store() -> VectorStore:
    global _GLOBAL_STORE
    with _STORE_LOCK:
        if _GLOBAL_STORE is None:
            _GLOBAL_STORE = VectorStore()
        return _GLOBAL_STORE


def set_vector_store(store: VectorStore | None) -> None:
    global _GLOBAL_STORE
    with _STORE_LOCK:
        _GLOBAL_STORE = store


__all__ = ["VectorStore", "VectorStoreError", "get_vector_store", "set_vector_store"]
