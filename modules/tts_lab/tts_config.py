from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from modules.pipeline.path_resolver import get_project_root, load_simple_yaml


@dataclass(frozen=True)
class TtsConfig:
    engine: str
    api_base_url: str
    default_voice: str
    sample_rate: int
    output_format: str
    forbidden_keywords: list[str]
    voiceover_volume: float


def load_tts_config() -> TtsConfig:
    raw = load_simple_yaml(get_project_root() / "configs" / "tts_pipeline.yaml")
    volume = raw.get("volume", {})
    return TtsConfig(
        engine=str(raw.get("engine", "gpt_sovits")),
        api_base_url=str(raw.get("api_base_url", "http://127.0.0.1:9880")),
        default_voice=str(raw.get("default_voice", "default")),
        sample_rate=int(raw.get("sample_rate", 32000)),
        output_format=str(raw.get("output_format", "wav")),
        forbidden_keywords=[str(item).lower() for item in raw.get("forbidden_keywords", []) if str(item).strip()],
        voiceover_volume=float(volume.get("voiceover", 1.0)) if isinstance(volume, dict) else 1.0,
    )


def load_voice_lab_config() -> dict:
    path = get_project_root() / "voice-lab" / "config.yaml"
    return load_simple_yaml(path)


def resolve_project_path(value: str) -> Path:
    raw = Path(value)
    return raw if raw.is_absolute() else get_project_root() / value


def resolve_voice_lab_path(value: str) -> Path:
    raw = Path(value)
    return raw if raw.is_absolute() else get_project_root() / "voice-lab" / value
