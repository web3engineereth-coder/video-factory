#!/usr/bin/env python3
"""Offline video analysis with pretrained YOLO (inference only, no training)."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import cv2
from tqdm import tqdm
from ultralytics import YOLO

from device_utils import device_label, resolve_device

# COCO class ids kept for demo (not game-specific enemy)
ALLOWED_CLASS_IDS = [0, 1, 2, 3, 7]  # person, bicycle, car, motorcycle, truck
ALLOWED_CLASS_NAMES = ["person", "bicycle", "car", "motorcycle", "truck"]

DETECTION_NOTE = (
    "当前识别的是 COCO 通用类别（如 person），不是游戏里真正意义上的 enemy。"
    "本步骤仅演示目标检测跑通，不能称为 AI 已理解三角洲敌人。"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyze a local video with pretrained YOLO (offline only)."
    )
    parser.add_argument(
        "--input",
        "-i",
        required=True,
        help="Path to input video",
    )
    parser.add_argument("--model", type=str, default="yolov8n.pt", help="YOLO weights path")
    parser.add_argument("--conf", type=float, default=0.35, help="Confidence threshold")
    parser.add_argument(
        "--sample-rate",
        type=int,
        default=1,
        help="Run detection every N frames (1 = every frame)",
    )
    parser.add_argument(
        "--output",
        "-o",
        required=True,
        help="Annotated output video path",
    )
    parser.add_argument(
        "--report",
        required=True,
        help="JSON report path",
    )
    parser.add_argument(
        "--frames-dir",
        type=str,
        default=None,
        help="Optional key frames directory (default: next to report)",
    )
    parser.add_argument("--max-keyframes", type=int, default=10)
    parser.add_argument(
        "--device",
        type=str,
        default="mps",
        help="auto | mps | cpu | cuda",
    )
    return parser.parse_args()


def resolve_model_path(model_arg: str) -> str:
    path = Path(model_arg)
    if path.is_file():
        return str(path.resolve())
    candidate = Path(__file__).resolve().parents[1] / "models" / model_arg
    if candidate.is_file():
        return str(candidate.resolve())
    return model_arg


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def predict_frame(model: YOLO, frame, conf: float, device: str):
    return model.predict(
        frame,
        conf=conf,
        device=device,
        classes=ALLOWED_CLASS_IDS,
        verbose=False,
    )[0]


def main() -> None:
    args = parse_args()
    if args.sample_rate < 1:
        raise SystemExit("--sample-rate must be >= 1")

    input_path = Path(args.input).resolve()
    if not input_path.is_file():
        raise SystemExit(f"Input video not found: {input_path}")

    output_path = Path(args.output).resolve()
    report_path = Path(args.report).resolve()
    frames_dir = (
        Path(args.frames_dir).resolve()
        if args.frames_dir
        else report_path.parent / "frames"
    )
    ensure_parent(output_path)
    ensure_parent(report_path)
    frames_dir.mkdir(parents=True, exist_ok=True)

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

    model_path = resolve_model_path(args.model)
    requested_device = args.device
    device = resolve_device(requested_device)
    device_fallback = False
    print(f"Using device: {device_label(device)}")
    model = YOLO(model_path)

    class_counter: Counter[str] = Counter()
    per_frame_counts: list[int] = []
    keyframe_candidates: list[tuple[int, int, object]] = []

    last_annotated = None
    frame_idx = 0

    def run_detection(frame):
        nonlocal device, device_fallback
        try:
            return predict_frame(model, frame, args.conf, device)
        except Exception as exc:
            if device == "mps":
                print(f"Warning: MPS inference failed ({exc}), falling back to CPU.")
                device = "cpu"
                device_fallback = True
                return predict_frame(model, frame, args.conf, device)
            raise

    with tqdm(total=total_frames if total_frames > 0 else None, desc="Analyzing") as pbar:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            run_detect = frame_idx % args.sample_rate == 0
            if run_detect:
                results = run_detection(frame)
                annotated = results.plot()
                count = len(results.boxes) if results.boxes is not None else 0
                per_frame_counts.append(count)

                if results.boxes is not None and results.boxes.cls is not None:
                    names = results.names
                    for cls_id in results.boxes.cls.tolist():
                        label = names.get(int(cls_id), str(int(cls_id)))
                        class_counter[label] += 1

                keyframe_candidates.append((count, frame_idx, annotated.copy()))
                last_annotated = annotated
            else:
                annotated = last_annotated if last_annotated is not None else frame
                per_frame_counts.append(per_frame_counts[-1] if per_frame_counts else 0)

            writer.write(annotated)
            frame_idx += 1
            pbar.update(1)

    cap.release()
    writer.release()

    keyframe_candidates.sort(key=lambda x: (-x[0], x[1]))
    saved = 0
    used_indices: set[int] = set()
    for count, idx, image in keyframe_candidates:
        if saved >= args.max_keyframes:
            break
        if idx in used_indices:
            continue
        out_name = frames_dir / f"frame_{idx:06d}_det{count}.jpg"
        cv2.imwrite(str(out_name), image)
        used_indices.add(idx)
        saved += 1

    report = {
        "input_video": str(input_path),
        "output_video": str(output_path),
        "width": width,
        "height": height,
        "fps": round(float(fps), 4),
        "total_frames": frame_idx,
        "sample_rate": args.sample_rate,
        "model": model_path,
        "model_type": "pretrained_coco",
        "device_requested": requested_device,
        "device": device,
        "device_fallback_to_cpu": device_fallback,
        "conf": args.conf,
        "allowed_classes": ALLOWED_CLASS_NAMES,
        "detection_note": DETECTION_NOTE,
        "class_counts": dict(class_counter),
        "per_frame_detection_counts": per_frame_counts,
        "key_frames_dir": str(frames_dir),
        "key_frames_saved": saved,
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"Done. Annotated video: {output_path}")
    print(f"Report: {report_path}")
    print(DETECTION_NOTE)


if __name__ == "__main__":
    main()
