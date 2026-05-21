#!/usr/bin/env python3
"""Train a custom YOLO model for offline enemy detection."""

from __future__ import annotations

import argparse
from pathlib import Path

from ultralytics import YOLO

from device_utils import device_label, resolve_device


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train custom enemy detector (offline).")
    parser.add_argument(
        "--data",
        type=str,
        default="datasets/data.yaml",
        help="Dataset YAML path",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="yolov8n.pt",
        help="Base model weights",
    )
    parser.add_argument("--epochs", type=int, default=50, help="Training epochs")
    parser.add_argument("--imgsz", type=int, default=640, help="Training image size")
    parser.add_argument(
        "--project",
        type=str,
        default="runs/detect",
        help="Ultralytics project directory",
    )
    parser.add_argument(
        "--name",
        type=str,
        default="train",
        help="Run name under project",
    )
    parser.add_argument(
        "--device",
        type=str,
        default="auto",
        help="auto | mps (Apple M 系列) | cpu | cuda",
    )
    parser.add_argument(
        "--batch",
        type=int,
        default=8,
        help="Batch size (Mac 建议 8，显存/内存不足可改为 4)",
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


def main() -> None:
    args = parse_args()
    project_root = Path(__file__).resolve().parents[1]
    data_path = (project_root / args.data).resolve() if not Path(args.data).is_absolute() else Path(args.data).resolve()
    if not data_path.is_file():
        raise SystemExit(f"Dataset config not found: {data_path}")

    model_path = resolve_model_path(args.model)
    device = resolve_device(args.device)
    print(f"Using device: {device_label(device)}")
    model = YOLO(model_path)

    project = (project_root / args.project).resolve() if not Path(args.project).is_absolute() else Path(args.project)
    results = model.train(
        data=str(data_path),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=device,
        project=str(project),
        name=args.name,
        exist_ok=True,
    )

    save_dir = Path(results.save_dir)
    best_pt = save_dir / "weights" / "best.pt"
    print(f"Training finished. Results: {save_dir}")
    if best_pt.is_file():
        print(f"Best weights: {best_pt.resolve()}")
    else:
        print("Warning: best.pt not found yet; check the run directory.")


if __name__ == "__main__":
    main()
