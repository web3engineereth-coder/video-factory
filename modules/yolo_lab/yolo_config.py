from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from modules.pipeline.path_resolver import get_project_root, load_simple_yaml


@dataclass(frozen=True)
class YoloOutputNames:
    preview_detect: str
    detections: str
    best_config: str
    extracted_frames: str


@dataclass(frozen=True)
class YoloPipelineConfig:
    default_conf: float
    default_iou: float
    default_imgsz: int
    default_tracker: str
    default_device: str
    default_sample_rate: int
    enable_tracking: bool
    output_names: YoloOutputNames


def _to_float(value: object, fallback: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def _to_int(value: object, fallback: int) -> int:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return fallback


def load_yolo_config(path: Path | None = None) -> YoloPipelineConfig:
    config_path = path or (get_project_root() / "configs" / "yolo_pipeline.yaml")
    raw = load_simple_yaml(config_path)
    outputs = raw.get("output_names", {}) if isinstance(raw.get("output_names", {}), dict) else {}
    return YoloPipelineConfig(
        default_conf=_to_float(raw.get("default_conf"), 0.35),
        default_iou=_to_float(raw.get("default_iou"), 0.45),
        default_imgsz=_to_int(raw.get("default_imgsz"), 1280),
        default_tracker=str(raw.get("default_tracker", "bytetrack.yaml")),
        default_device=str(raw.get("default_device", "mps")),
        default_sample_rate=_to_int(raw.get("default_sample_rate"), 1),
        enable_tracking=bool(raw.get("enable_tracking", False)),
        output_names=YoloOutputNames(
            preview_detect=str(outputs.get("preview_detect", "preview_detect.mp4")),
            detections=str(outputs.get("detections", "detections.json")),
            best_config=str(outputs.get("best_config", "best_config.json")),
            extracted_frames=str(outputs.get("extracted_frames", "extracted_frames")),
        ),
    )
