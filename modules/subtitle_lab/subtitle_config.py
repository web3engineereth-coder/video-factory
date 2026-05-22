from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from modules.pipeline.path_resolver import get_project_root, load_simple_yaml


@dataclass(frozen=True)
class SubtitleConfig:
    engine: str
    default_format: list[str]
    language: str
    output_encoding: str
    forbidden_keywords: list[str]
    font_size: int
    max_chars_per_line: int
    position: str
    safe_margin_bottom: int


def _config_path() -> Path:
    return get_project_root() / "configs" / "subtitle_pipeline.yaml"


def load_subtitle_config() -> SubtitleConfig:
    raw = load_simple_yaml(_config_path())
    fmt = raw.get("default_format", ["srt", "ass"])
    style = raw.get("style") if isinstance(raw.get("style"), dict) else {}
    return SubtitleConfig(
        engine=str(raw.get("engine", "script_alignment")),
        default_format=[str(f) for f in fmt] if isinstance(fmt, list) else ["srt", "ass"],
        language=str(raw.get("language", "zh-CN")),
        output_encoding=str(raw.get("output_encoding", "utf-8")),
        forbidden_keywords=[str(w) for w in raw.get("forbidden_keywords", [])],
        font_size=int(style.get("font_size", 58)),
        max_chars_per_line=int(style.get("max_chars_per_line", 16)),
        position=str(style.get("position", "bottom")),
        safe_margin_bottom=int(style.get("safe_margin_bottom", 180)),
    )
