"""Sentence-aware text chunking with overlap and page metadata."""
from __future__ import annotations

import hashlib
import re
from typing import Any

from multilingual.tokenizer import estimate_subword_tokens

DEFAULT_CHUNK_SIZE = 900
DEFAULT_CHUNK_OVERLAP = 150

# Sentence boundaries: Latin ., !, ?  plus Devanagari danda and newlines.
_SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?।])\s+|\n+")


def split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in _SENTENCE_BOUNDARY_RE.split(text or "") if p and p.strip()]
    return parts


def _tail_overlap(text: str, overlap: int) -> str:
    if overlap <= 0 or not text:
        return ""
    tail = text[-overlap:]
    # Prefer starting at a word boundary so we do not cut a number or word in half.
    space = tail.find(" ")
    if 0 <= space < len(tail) - 1:
        tail = tail[space + 1:]
    return tail.strip()


def chunk_page_text(text: str, page_number: int = 1, *, chunk_size: int = DEFAULT_CHUNK_SIZE,
                    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP) -> list[dict[str, Any]]:
    """Split one page's cleaned text into overlapping chunks of ~chunk_size chars."""
    text = (text or "").strip()
    if not text:
        return []
    if chunk_overlap >= chunk_size:
        chunk_overlap = max(0, chunk_size // 4)

    sentences = split_sentences(text)
    chunks: list[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current.strip():
            chunks.append(current.strip())
        current = ""

    for sentence in sentences:
        if len(sentence) > chunk_size:
            # Very long sentence (e.g. a table row run): window it with overlap.
            flush()
            start = 0
            step = max(1, chunk_size - chunk_overlap)
            while start < len(sentence):
                piece = sentence[start:start + chunk_size].strip()
                if piece:
                    chunks.append(piece)
                if start + chunk_size >= len(sentence):
                    break
                start += step
            continue
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            flush()
            overlap_text = _tail_overlap(chunks[-1] if chunks else "", chunk_overlap)
            current = f"{overlap_text} {sentence}".strip() if overlap_text else sentence
    flush()

    result = []
    for i, chunk_text in enumerate(chunks):
        chunk_text = re.sub(r"\s+", " ", chunk_text).strip()
        if len(chunk_text) < 10:
            continue
        result.append({
            "page_number": page_number,
            "local_index": i,
            "text": chunk_text,
            "char_count": len(chunk_text),
            "token_count": estimate_subword_tokens(chunk_text),
            "content_hash": hashlib.sha256(chunk_text.encode("utf-8")).hexdigest(),
        })
    return result


def chunk_pages(pages: list[dict[str, Any]], *, chunk_size: int = DEFAULT_CHUNK_SIZE,
                chunk_overlap: int = DEFAULT_CHUNK_OVERLAP) -> list[dict[str, Any]]:
    """Chunk cleaned pages; each chunk keeps page number and global chunk_index."""
    all_chunks: list[dict[str, Any]] = []
    for page in pages:
        page_chunks = chunk_page_text(
            page.get("text", ""), int(page.get("page_number", 1)),
            chunk_size=chunk_size, chunk_overlap=chunk_overlap,
        )
        for chunk in page_chunks:
            chunk["chunk_index"] = len(all_chunks)
            all_chunks.append(chunk)
    return all_chunks


__all__ = ["split_sentences", "chunk_page_text", "chunk_pages", "DEFAULT_CHUNK_SIZE", "DEFAULT_CHUNK_OVERLAP"]
