#!/usr/bin/env python3
"""Extract frames from a local MP4 for manual labeling."""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
from tqdm import tqdm


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract frames from local MP4 at a fixed interval."
    )
    parser.add_argument("input", type=str, help="Path to input MP4")
    parser.add_argument(
        "--interval",
        type=int,
        default=30,
        help="Save one frame every N frames",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="datasets/images/raw",
        help="Output directory for extracted images",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.interval < 1:
        raise SystemExit("--interval must be >= 1")

    input_path = Path(args.input).resolve()
    if not input_path.is_file():
        raise SystemExit(f"Input video not found: {input_path}")

    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(input_path))
    if not cap.isOpened():
        raise SystemExit(f"Failed to open video: {input_path}")

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    saved = 0
    frame_idx = 0

    with tqdm(total=total_frames if total_frames > 0 else None, desc="Extracting") as pbar:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if frame_idx % args.interval == 0:
                out_path = output_dir / f"{input_path.stem}_{frame_idx:06d}.jpg"
                cv2.imwrite(str(out_path), frame)
                saved += 1
            frame_idx += 1
            pbar.update(1)

    cap.release()
    print(f"Extracted {saved} frames to {output_dir}")


if __name__ == "__main__":
    main()
