#!/usr/bin/env python3
"""Train player_v1 YOLO model (player class only, not enemy)."""

from __future__ import annotations

import sys
from pathlib import Path

from dataset_paths import PLAYER_MERGED, PROJECT_ROOT, RUNS
from device_utils import device_label, resolve_device

WEIGHTS_OUT = RUNS / "player" / "player_v1" / "weights" / "best.pt"


def main() -> None:
    data_yaml = PLAYER_MERGED / "data.yaml"
    if not data_yaml.is_file():
        raise SystemExit(
            f"Missing merged dataset: {data_yaml}\n"
            "Run: uv run python scripts/merge_datasets.py --mode player"
        )

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise SystemExit("ultralytics not installed. Run: uv sync") from exc

    device = resolve_device("mps")
    print(f"Training player_v1 on device: {device_label(device)}")
    print(f"Data: {data_yaml}")
    print("Model purpose: detect in-game player (not enemy, not friend/foe classification)")

    model = YOLO("yolov8n.pt")
    results = model.train(
        data=str(data_yaml.resolve()),
        epochs=30,
        imgsz=640,
        batch=8,
        device=device,
        project=str((RUNS / "player").resolve()),
        name="player_v1",
        exist_ok=True,
    )

    # Ultralytics may save under runs/player/player_v1 or nested detect/
    candidates = [
        WEIGHTS_OUT,
        RUNS / "player" / "player_v1" / "weights" / "best.pt",
        PROJECT_ROOT / "runs" / "detect" / "player" / "player_v1" / "weights" / "best.pt",
    ]
    found = None
    for cand in candidates:
        if cand.is_file() and cand.stat().st_size > 1024:
            found = cand
            break
    if not found:
        for path in RUNS.rglob("best.pt"):
            if "player" in str(path):
                found = path
                break

    if not found:
        raise SystemExit(
            f"Training finished but best.pt not found under {RUNS / 'player'}\n"
            f"Ultralytics save_dir: {getattr(results, 'save_dir', 'unknown')}"
        )

    print(f"OK: player_v1 weights -> {found}")
    print("This is a player detector, NOT an enemy model.")


if __name__ == "__main__":
    main()
