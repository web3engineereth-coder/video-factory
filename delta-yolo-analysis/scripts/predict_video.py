#!/usr/bin/env python3
"""Predict player boxes on a local video using trained player_v1 weights."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import cv2
from tqdm import tqdm

from dataset_paths import OUTPUT, PROJECT_ROOT
from device_utils import device_label, resolve_device

DEFAULT_MODEL = PROJECT_ROOT / "runs" / "player" / "player_v1" / "weights" / "best.pt"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run player_v1 detection on a video.")
    parser.add_argument("--model", default=str(DEFAULT_MODEL), help="Path to best.pt")
    parser.add_argument("--input", required=True, help="Input video path")
    parser.add_argument("--output", required=True, help="Output annotated video")
    parser.add_argument("--report", default=None, help="JSON report path")
    parser.add_argument("--conf", type=float, default=0.35)
    parser.add_argument("--device", default="mps")
    return parser.parse_args()


def resolve_model(path: Path) -> Path:
    p = path.resolve()
    if p.is_file() and p.stat().st_size > 1024:
        return p
    # Search under runs/player
    runs = PROJECT_ROOT / "runs"
    if runs.is_dir():
        for candidate in runs.rglob("best.pt"):
            if "player" in str(candidate) and candidate.stat().st_size > 1024:
                return candidate.resolve()
    raise SystemExit(
        f"player model not found: {path}\n"
        "Train first: uv run python scripts/train_player_model.py\n"
        "Do NOT use yolov8n.pt as a substitute."
    )


def main() -> None:
    args = parse_args()
    model_path = resolve_model(Path(args.model))
    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()
    report_path = (
        Path(args.report).resolve()
        if args.report
        else output_path.with_name(output_path.stem + "_report.json")
    )

    if not input_path.is_file():
        raise SystemExit(f"Input video not found: {input_path}")

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise SystemExit("ultralytics not installed") from exc

    device = resolve_device(args.device)
    print(f"Model: {model_path}")
    print(f"Device: {device_label(device)}")
    print("Purpose: player detection only (not enemy / not team classification)")

    model = YOLO(str(model_path))
    names = model.names or {0: "player"}

    cap = cv2.VideoCapture(str(input_path))
    if not cap.isOpened():
        raise SystemExit(f"Cannot open video: {input_path}")

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(output_path), fourcc, fps, (width, height))

    class_counter: Counter[str] = Counter()
    per_frame: list[int] = []

    with tqdm(total=total_frames if total_frames > 0 else None, desc="player_v1") as pbar:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            results = model.predict(
                frame,
                conf=args.conf,
                device=device,
                verbose=False,
            )[0]
            annotated = results.plot()
            count = 0
            if results.boxes is not None and results.boxes.cls is not None:
                count = len(results.boxes)
                for cls_id in results.boxes.cls.tolist():
                    label = names.get(int(cls_id), str(int(cls_id)))
                    class_counter[label] += 1
            per_frame.append(count)
            writer.write(annotated)
            pbar.update(1)

    cap.release()
    writer.release()

    report = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": str(model_path),
        "model_name": "player_v1",
        "model_purpose": "Detect in-game player targets. NOT enemy model. NOT friend/foe classification.",
        "input_video": str(input_path),
        "output_video": str(output_path),
        "device": device,
        "conf": args.conf,
        "width": width,
        "height": height,
        "fps": round(float(fps), 4),
        "total_frames": len(per_frame),
        "class_counts": dict(class_counter),
        "per_frame_detection_counts": per_frame,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"OK: {output_path}")
    print(f"OK: {report_path}")
    print(f"Detections (by class): {dict(class_counter)}")


if __name__ == "__main__":
    main()
