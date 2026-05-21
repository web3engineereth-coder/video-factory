"""Shared paths for dataset / training scripts."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASETS_RAW = PROJECT_ROOT / "datasets_raw"
DATASETS = PROJECT_ROOT / "datasets"
OUTPUT = PROJECT_ROOT / "output"
RUNS = PROJECT_ROOT / "runs"

DELTA_FORCE_RAW = DATASETS_RAW / "delta-force-player-1487"
PLAYER_MERGED = DATASETS / "player_merged"

# Roboflow defaults (override via env if needed)
ROBOFLOW_WORKSPACE_DEFAULT = "yolov8-kaoxh"
ROBOFLOW_PROJECT_DEFAULT = "delta-force-a6yrz-ifn4r"
ROBOFLOW_VERSION_DEFAULT = "1"

PLAYER_LIKE_LABELS = {
    "player": 0,
    "person": 0,
    "target": 0,
    "enemy": 0,
    "Enemy": 0,
    "Enemy_normal": 0,
    "Enemy_thermal": 0,
    "opponent": 0,
}
