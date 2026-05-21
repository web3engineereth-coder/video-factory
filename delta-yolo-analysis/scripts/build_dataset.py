#!/usr/bin/env python3
"""Build YOLO train/val dataset from local MP4s (optional auto-label)."""

from __future__ import annotations

import argparse
import random
import shutil
from pathlib import Path

import cv2
from tqdm import tqdm
from ultralytics import YOLO

from device_utils import device_label, resolve_device

# COCO class names we map to enemy (class 0) when auto-labeling
DEFAULT_AUTO_CLASSES = ("person",)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build enemy YOLO dataset from MP4s.")
    parser.add_argument(
        "--input-dir",
        type=str,
        default="input",
        help="Directory with source MP4 files",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=30,
        help="Extract one frame every N frames",
    )
    parser.add_argument(
        "--val-ratio",
        type=float,
        default=0.2,
        help="Fraction of images for validation",
    )
    parser.add_argument(
        "--auto-label",
        action="store_true",
        help="Use pretrained YOLO to generate enemy pseudo-labels",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="yolov8n.pt",
        help="Weights for auto-labeling",
    )
    parser.add_argument(
        "--conf",
        type=float,
        default=0.35,
        help="Confidence threshold for auto-labeling",
    )
    parser.add_argument(
        "--classes",
        type=str,
        default="person",
        help="Comma-separated COCO classes to map to enemy (e.g. person)",
    )
    parser.add_argument(
        "--device",
        type=str,
        default="auto",
        help="auto | mps | cpu | cuda",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for train/val split",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing train/val directories",
    )
    return parser.parse_args()


def resolve_model_path(model_arg: str) -> str:
    path = Path(model_arg)
    if path.is_file():
        return str(path.resolve())
    candidate = Path("models") / model_arg
    if candidate.is_file():
        return str(candidate.resolve())
    return model_arg


def extract_frames(video_path: Path, interval: int, staging: Path) -> list[Path]:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise SystemExit(f"Cannot open video: {video_path}")

    saved: list[Path] = []
    frame_idx = 0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    with tqdm(total=total if total > 0 else None, desc=f"Extract {video_path.name}") as pbar:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if frame_idx % interval == 0:
                out = staging / f"{video_path.stem}_{frame_idx:06d}.jpg"
                cv2.imwrite(str(out), frame)
                saved.append(out)
            frame_idx += 1
            pbar.update(1)

    cap.release()
    return saved


def box_to_yolo_line(cls_id: int, xyxy, width: int, height: int) -> str:
    x1, y1, x2, y2 = xyxy
    x_center = ((x1 + x2) / 2) / width
    y_center = ((y1 + y2) / 2) / height
    box_w = (x2 - x1) / width
    box_h = (y2 - y1) / height
    return f"{cls_id} {x_center:.6f} {y_center:.6f} {box_w:.6f} {box_h:.6f}"


def auto_label_image(
    model: YOLO,
    image_path: Path,
    device: str,
    conf: float,
    allowed_names: set[str],
) -> list[str]:
    frame = cv2.imread(str(image_path))
    if frame is None:
        return []
    h, w = frame.shape[:2]
    results = model.predict(frame, conf=conf, device=device, verbose=False)[0]
    lines: list[str] = []
    if results.boxes is None:
        return lines
    names = results.names
    for box in results.boxes:
        cls_id = int(box.cls.item())
        label = names.get(cls_id, "")
        if label not in allowed_names:
            continue
        xyxy = box.xyxy[0].tolist()
        lines.append(box_to_yolo_line(0, xyxy, w, h))
    return lines


def write_split(
    items: list[tuple[Path, list[str]]],
    images_dir: Path,
    labels_dir: Path,
) -> int:
    images_dir.mkdir(parents=True, exist_ok=True)
    labels_dir.mkdir(parents=True, exist_ok=True)
    labeled = 0
    for image_path, lines in items:
        if not lines:
            continue
        dest_img = images_dir / image_path.name
        shutil.copy2(image_path, dest_img)
        label_path = labels_dir / f"{image_path.stem}.txt"
        label_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        labeled += 1
    return labeled


def main() -> None:
    args = parse_args()
    if args.interval < 1:
        raise SystemExit("--interval must be >= 1")
    if not 0 < args.val_ratio < 1:
        raise SystemExit("--val-ratio must be between 0 and 1")

    input_dir = Path(args.input_dir).resolve()
    videos = sorted(input_dir.glob("*.mp4")) + sorted(input_dir.glob("*.MP4"))
    if not videos:
        raise SystemExit(f"No MP4 files in {input_dir}")

    staging = Path("datasets/images/staging").resolve()
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)

    all_images: list[Path] = []
    for video in videos:
        all_images.extend(extract_frames(video, args.interval, staging))
    print(f"Extracted {len(all_images)} frames to {staging}")

    allowed = {c.strip() for c in args.classes.split(",") if c.strip()}
    device = resolve_device(args.device)
    model = None
    if args.auto_label:
        print(f"Auto-label device: {device_label(device)}")
        print(f"Mapping COCO classes {sorted(allowed)} -> enemy (0)")
        model = YOLO(resolve_model_path(args.model))

    labeled_items: list[tuple[Path, list[str]]] = []
    skipped_empty = 0
    for image_path in tqdm(all_images, desc="Labeling"):
        if args.auto_label and model is not None:
            lines = auto_label_image(model, image_path, device, args.conf, allowed)
        else:
            lines = []
        if lines:
            labeled_items.append((image_path, lines))
        else:
            skipped_empty += 1

    if not labeled_items:
        raise SystemExit(
            "No labeled images. Use --auto-label or add manual labels under datasets/images/staging "
            "with matching .txt files, then rerun."
        )

    random.seed(args.seed)
    random.shuffle(labeled_items)
    split_at = max(1, int(len(labeled_items) * (1 - args.val_ratio)))
    if split_at >= len(labeled_items) and len(labeled_items) > 1:
        split_at = len(labeled_items) - 1
    train_items = labeled_items[:split_at]
    val_items = labeled_items[split_at:] or labeled_items[-1:]

    root = Path("datasets")
    for sub in ("images/train", "images/val", "labels/train", "labels/val"):
        target = root / sub
        if args.force and target.exists():
            shutil.rmtree(target)

    train_count = write_split(train_items, root / "images/train", root / "labels/train")
    val_count = write_split(val_items, root / "images/val", root / "labels/val")

    shutil.rmtree(staging, ignore_errors=True)

    print(f"Dataset ready: train={train_count}, val={val_count}, skipped_empty={skipped_empty}")
    print(f"Config: {root / 'data.yaml'}")
    print("Next: uv run python scripts/train_custom.py --data datasets/data.yaml --device mps")


if __name__ == "__main__":
    main()
