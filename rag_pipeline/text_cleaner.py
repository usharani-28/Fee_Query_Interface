"""Cleaning of text extracted from institutional PDF documents."""
from __future__ import annotations

import re
from typing import Any

from multilingual.text_normalizer import normalize_unicode

_INVISIBLE_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad]")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_BOUNDARY_START_RE = re.compile(
    r"^(?:[-*•●▪◦]|\(?\d{1,2}[.)]|[a-zA-Z][.)]|(?:Note|TABLE|ANNEXURE|SECTION|CHAPTER|PART)\b)"
)
_ROMAN_HEADING_RE = re.compile(r"^(?:[IVXLC]+\.|[A-Z][A-Z\s&/()-]{6,})$")
# Repeated running header/footer of the fictional sample documents; ignored so
# retrieved passages start with real content. Real uploads are unaffected.
_DEMO_BOILERPLATE_RE = re.compile(
    r"^(?:EDUCATION FEE QUERY ASSISTANT\s*\|\s*DEMONSTRATION DOCUMENT \(FICTIONAL\)|"
    r"Fictional demonstration data for academic project testing only\b.*)$",
    re.IGNORECASE,
)
_DEMO_LABEL_START_RE = re.compile(
    r"^(?:This is demonstration data\.|Fictional\b.*\b(?:academic project|demonstration data)\b)",
    re.IGNORECASE,
)


def clean_text(raw: str) -> str:
    """Clean PDF page text while preserving fee amounts, dates and codes."""
    if not raw:
        return ""
    text = normalize_unicode(raw)
    text = _INVISIBLE_RE.sub("", text)
    text = _CONTROL_RE.sub(" ", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # De-hyphenate words broken across lines ("institu-\ntional" -> "institutional")
    text = re.sub(r"(?<=[A-Za-z])-\s*\n\s*(?=[a-z])", "", text)
    # Normalise currency OCR artefacts (keeps values intact)
    text = re.sub(r"\bRs\s*\.\s*", "Rs. ", text)
    text = re.sub(r"(?<=\d)\s+,\s+(?=\d)", ",", text)
    text = re.sub(r"[ \t]+([,.;:!?%])", r"\1", text)

    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    paragraphs: list[str] = []
    buffer: list[str] = []
    skip_demo_label = False

    def flush() -> None:
        if buffer:
            paragraphs.append(" ".join(buffer))
            buffer.clear()

    for line in lines:
        if not line:
            flush()
            continue
        if skip_demo_label:
            # Continuation line(s) of the wrapped fictional-data label.
            if line.endswith((".", "!", "?")):
                skip_demo_label = False
            continue
        # Remove standalone page-number lines ("Page 3", "3", "- 3 -")
        if re.fullmatch(r"(?:page\s*)?[-–]?\s*\d{1,3}\s*[-–]?", line, flags=re.IGNORECASE):
            continue
        if _DEMO_BOILERPLATE_RE.match(line):
            continue
        if _DEMO_LABEL_START_RE.match(line):
            skip_demo_label = not line.endswith((".", "!", "?"))
            continue
        if _BOUNDARY_START_RE.match(line) or _ROMAN_HEADING_RE.match(line):
            flush()
            buffer.append(line)
        else:
            buffer.append(line)
    flush()

    cleaned = "\n".join(p.strip() for p in paragraphs if p.strip())
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def clean_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return pages with cleaned text; drops pages with no meaningful text."""
    out = []
    for page in pages:
        cleaned = clean_text(page.get("text", ""))
        if len(cleaned) >= 10:
            out.append({"page_number": page.get("page_number", 1), "text": cleaned})
    return out


__all__ = ["clean_text", "clean_pages"]
