"""Normalize text before GPT-SoVITS synthesis (pronunciation-friendly)."""

from __future__ import annotations

import json
import re
from pathlib import Path

DEFAULT_TERMS = Path(__file__).resolve().parents[1] / "config" / "tts_terms.json"


def load_terms(path: Path | None = None) -> dict[str, str]:
    terms_path = path or DEFAULT_TERMS
    if not terms_path.is_file():
        return {}
    data = json.loads(terms_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid tts_terms.json: {terms_path}")
    return {str(k): str(v) for k, v in data.items()}


def normalize_for_tts(text: str, terms: dict[str, str] | None = None) -> str:
    """Apply longest-first term replacements for TTS only (not subtitles)."""
    mapping = terms if terms is not None else load_terms()
    if not mapping:
        return text
    keys = sorted(mapping.keys(), key=len, reverse=True)
    out = text
    for key in keys:
        if not key:
            continue
        out = re.sub(re.escape(key), mapping[key], out, flags=re.IGNORECASE if key.isascii() else 0)
    return out


def write_tts_sidecar(subtitle_path: Path, tts_path: Path, terms_path: Path | None = None) -> str:
    """Read subtitle script, write TTS-normalized copy; return TTS text."""
    raw = subtitle_path.read_text(encoding="utf-8")
    normalized = normalize_for_tts(raw, load_terms(terms_path))
    tts_path.write_text(normalized, encoding="utf-8")
    return normalized
