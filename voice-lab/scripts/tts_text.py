"""Split long narration text into TTS-friendly chunks."""

from __future__ import annotations

import re

SENTENCE_END = re.compile(r"([。！？!?；;])")
MAX_CHARS_DEFAULT = 120


def split_text_chunks(text: str, max_chars: int = MAX_CHARS_DEFAULT) -> list[str]:
    """Split by blank lines, then sentence punctuation, then merge up to max_chars."""
    text = text.strip()
    if not text:
        return []

    if len(text) <= max_chars and "\n" not in text:
        return [text]

    paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    chunks: list[str] = []

    for block in _merge_paragraphs(paragraphs, max_chars):
        chunks.extend(_split_paragraph(block, max_chars))

    if not chunks:
        return [text]
    return chunks


def _merge_paragraphs(paragraphs: list[str], max_chars: int) -> list[str]:
    """Join short paragraphs so newlines alone do not force extra API calls."""
    if not paragraphs:
        return []
    blocks: list[str] = []
    current = ""
    for para in paragraphs:
        if not current:
            current = para
            continue
        combined = current + para
        if len(combined) <= max_chars:
            current = combined
        else:
            blocks.append(current)
            current = para
    if current:
        blocks.append(current)
    return blocks


def _split_paragraph(para: str, max_chars: int) -> list[str]:
    sentences: list[str] = []
    parts = SENTENCE_END.split(para)
    buf = ""
    for idx, part in enumerate(parts):
        buf += part
        if SENTENCE_END.fullmatch(part) or idx == len(parts) - 1:
            sent = buf.strip()
            if sent:
                sentences.append(sent)
            buf = ""

    if not sentences:
        sentences = [para]

    merged: list[str] = []
    current = ""
    for sent in sentences:
        if len(sent) > max_chars:
            if current:
                merged.append(current)
                current = ""
            merged.extend(_hard_split(sent, max_chars))
            continue
        if not current:
            current = sent
        elif len(current) + len(sent) <= max_chars:
            current += sent
        else:
            merged.append(current)
            current = sent
    if current:
        merged.append(current)
    return merged


def _hard_split(text: str, max_chars: int) -> list[str]:
    """Fallback when a single sentence exceeds max_chars."""
    out: list[str] = []
    start = 0
    while start < len(text):
        out.append(text[start : start + max_chars])
        start += max_chars
    return out
