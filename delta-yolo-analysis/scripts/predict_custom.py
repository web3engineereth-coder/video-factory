#!/usr/bin/env python3
"""Offline video inference with a custom-trained enemy model."""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
from tqdm import tqdm
from ultralytics import YOLO

from device_utils import device_label, resolve_device


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Annotate local MP4 with custom enemy model (offline only)."
    )
    parser.add_argument("input", type=str, help="Path to input MP4")
    parser.add_argument(
        "--model",
        type=str,
        required=True,
        help="Path to trained weights (e.g. runs/detect/train/weights/best.pt)",
    )
    parser.add_argument("--conf", type=float, default=0.35, help="Confidence threshold")
    parser.add_argument(
        "--sample-rate",
        type=int,
        default=1,
        help="Run detection every N frames (1 = every frame)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="output/custom_annotated.mp4",
        help="Annotated output video path",
    )
    parser.add_argument(
        "--device",
        type=str,
        default="auto",
        help="auto | mps (Apple M 系列) | cpu | cuda",
    )
    return parser.parse_args()


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def main() -> None:
    args = parse_args()
    if args.sample_rate < 1:
        raise SystemExit("--sample-rate must be >= 1")

    input_path = Path(args.input).resolve()
    model_path = Path(args.model).resolve()
    output_path = Path(args.output).resolve()

    if not input_path.is_file():
        raise SystemExit(f"Input video not found: {input_path}")
    if not model_path.is_file():
        raise SystemExit(f"Model weights not found: {model_path}")

    ensure_parent(output_path)

    cap = cv2.VideoCapture(str(input_path))
    if not cap.isOpened():
        raise SystemExit(f"Failed to open video: {input_path}")

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(output_path), fourcc, fps, (width, height))
    if not writer.isOpened():
        cap.release()
        raise SystemExit(f"Failed to create output video: {output_path}")

    device = resolve_device(args.device)
    print(f"Using device: {device_label(device)}")
    model = YOLO(str(model_path))
    last_annotated = None
    frame_idx = 0
    total_detections = 0

    with tqdm(total=total_frames if total_frames > 0 else None, desc="Predicting") as pbar:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            if frame_idx % args.sample_rate == 0:
                results = model.predict(
                    frame, conf=args.conf, device=device, verbose=False
                )[0]
                annotated = results.plot()
                count = len(results.boxes) if results.boxes is not None else 0
                total_detections += count
                last_annotated = annotated
            else:
                annotated = last_annotated if last_annotated is not None else frame

            writer.write(annotated)
            frame_idx += 1
            pbar.update(1)

    cap.release()
    writer.release()

    print(f"Done. Frames: {frame_idx}, detections (on sampled frames): {total_detections}")
    print(f"Output: {output_path}")


if __name__ == "__main__":
    main()
