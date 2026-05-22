from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from modules.pipeline.path_resolver import get_project_root, load_simple_yaml


@dataclass(frozen=True)
class EditConfig:
    supported_modes: list[str]
    output_resolution: str
    output_fps: int
    output_format: str
    keep_aspect_ratio: bool
    avoid_crop_detection_boxes: bool
    original_video_volume: float
    bgm_volume: float
    voiceover_volume: float
    forbidden_keywords: list[str]


def _config_path() -> Path:
    return get_project_root() / "configs" / "edit_pipeline.yaml"


def load_edit_config() -> EditConfig:
    raw = load_simple_yaml(_config_path())
    mode_block = raw.get("mode") if isinstance(raw.get("mode"), dict) else {}
    output_block = raw.get("output") if isinstance(raw.get("output"), dict) else {}
    video_block = raw.get("video") if isinstance(raw.get("video"), dict) else {}
    audio_block = raw.get("audio") if isinstance(raw.get("audio"), dict) else {}
    supported = mode_block.get("supported", ["preview_no_tts", "final_with_voice"])
    return EditConfig(
        supported_modes=[str(m) for m in supported] if isinstance(supported, list) else ["preview_no_tts", "final_with_voice"],
        output_resolution=str(output_block.get("resolution", "1080x1920")),
        output_fps=int(output_block.get("fps", 30)),
        output_format=str(output_block.get("format", "mp4")),
        keep_aspect_ratio=bool(video_block.get("keep_aspect_ratio", True)),
        avoid_crop_detection_boxes=bool(video_block.get("avoid_crop_detection_boxes", True)),
        original_video_volume=float(audio_block.get("original_video_volume", 0.15)),
        bgm_volume=float(audio_block.get("bgm_volume", 0.12)),
        voiceover_volume=float(audio_block.get("voiceover_volume", 1.0)),
        forbidden_keywords=[str(w) for w in raw.get("forbidden_keywords", [])],
    )
