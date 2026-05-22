#!/usr/bin/env python3
"""Compare default YOLO (COCO person) vs trained player_v1 on the same video."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from tqdm import tqdm

from dataset_paths import PROJECT_ROOT
from device_utils import device_label, resolve_device

DEFAULT_WEIGHTS = PROJECT_ROOT / "yolov8n.pt"
PLAYER_WEIGHTS = PROJECT_ROOT / "runs" / "player" / "player_v1" / "weights" / "best.pt"
DEFAULT_INPUT = PROJECT_ROOT / "input" / "video_01.mp4"
COMPARE_DIR = PROJECT_ROOT / "output" / "compare"

COCO_PERSON_CLASS = 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Side-by-side model comparison (offline).")
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="Input video")
    parser.add_argument("--conf", type=float, default=0.35, help="Confidence threshold")
    parser.add_argument("--device", default="mps", help="auto | mps | cpu | cuda")
    parser.add_argument(
        "--output-dir",
        default=str(COMPARE_DIR),
        help="Directory for compare outputs",
    )
    return parser.parse_args()


def resolve_weights(path: Path, label: str) -> Path:
    p = path.resolve()
    if not p.is_file() or p.stat().st_size < 1024:
        raise SystemExit(f"{label} weights not found: {p}")
    return p


def subtitle_font(size: int):
    from PIL import ImageFont

    for font_path in (
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
    ):
        if Path(font_path).is_file():
            return ImageFont.truetype(font_path, size)
    return ImageFont.load_default()


def draw_title_bar(frame_bgr: np.ndarray, title: str, bar_height: int = 52) -> np.ndarray:
    from PIL import Image, ImageDraw

    h, w = frame_bgr.shape[:2]
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    img = Image.fromarray(rgb)
    bar = Image.new("RGB", (w, bar_height), (24, 24, 28))
    draw = ImageDraw.Draw(bar)
    font = subtitle_font(28)
    bbox = draw.textbbox((0, 0), title, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = (w - tw) // 2
    y = (bar_height - th) // 2
    draw.text((x + 1, y + 1), title, font=font, fill=(0, 0, 0))
    draw.text((x, y), title, font=font, fill=(255, 255, 255))
    combined = Image.new("RGB", (w, bar_height + h))
    combined.paste(bar, (0, 0))
    combined.paste(img, (0, bar_height))
    return cv2.cvtColor(np.asarray(combined), cv2.COLOR_RGB2BGR)


def hstack_frames(left: np.ndarray, right: np.ndarray) -> np.ndarray:
    if left.shape[0] != right.shape[0]:
        right = cv2.resize(right, (right.shape[1], left.shape[0]))
    return np.hstack([left, right])


def run_compare(
    input_path: Path,
    out_dir: Path,
    conf: float,
    device: str,
) -> dict:
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise SystemExit("ultralytics not installed. Run: uv sync") from exc

    default_weights = resolve_weights(DEFAULT_WEIGHTS, "Default YOLO")
    player_weights = resolve_weights(PLAYER_WEIGHTS, "player_v1")

    default_out = out_dir / "default_yolo.mp4"
    player_out = out_dir / "player_v1.mp4"
    side_out = out_dir / "side_by_side_compare.mp4"
    report_path = out_dir / "compare_report.json"

    default_model = YOLO(str(default_weights))
    player_model = YOLO(str(player_weights))
    player_names = player_model.names or {0: "player"}

    cap = cv2.VideoCapture(str(input_path))
    if not cap.isOpened():
        raise SystemExit(f"Cannot open video: {input_path}")

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    out_dir.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    title_bar_h = 52
    panel_h = height + title_bar_h

    w_default = cv2.VideoWriter(str(default_out), fourcc, fps, (width, height))
    w_player = cv2.VideoWriter(str(player_out), fourcc, fps, (width, height))
    w_side = cv2.VideoWriter(str(side_out), fourcc, fps, (width * 2, panel_h))

    default_counts: Counter[str] = Counter()
    player_counts: Counter[str] = Counter()
    default_per_frame: list[int] = []
    player_per_frame: list[int] = []

    desc = "compare_models"
    with tqdm(total=total_frames if total_frames > 0 else None, desc=desc) as pbar:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            default_res = default_model.predict(
                frame,
                conf=conf,
                device=device,
                classes=[COCO_PERSON_CLASS],
                verbose=False,
            )[0]
            player_res = player_model.predict(
                frame,
                conf=conf,
                device=device,
                verbose=False,
            )[0]

            default_frame = default_res.plot()
            player_frame = player_res.plot()

            d_count = 0
            if default_res.boxes is not None and default_res.boxes.cls is not None:
                d_count = len(default_res.boxes)
                for cls_id in default_res.boxes.cls.tolist():
                    name = default_model.names.get(int(cls_id), str(int(cls_id)))
                    default_counts[name] += 1

            p_count = 0
            if player_res.boxes is not None and player_res.boxes.cls is not None:
                p_count = len(player_res.boxes)
                for cls_id in player_res.boxes.cls.tolist():
                    label = player_names.get(int(cls_id), str(int(cls_id)))
                    player_counts[label] += 1

            default_per_frame.append(d_count)
            player_per_frame.append(p_count)

            w_default.write(default_frame)
            w_player.write(player_frame)

            left_panel = draw_title_bar(default_frame, "默认 YOLO person", title_bar_h)
            right_panel = draw_title_bar(player_frame, "自训练 player_v1", title_bar_h)
            w_side.write(hstack_frames(left_panel, right_panel))
            pbar.update(1)

    cap.release()
    w_default.release()
    w_player.release()
    w_side.release()

    default_total = sum(default_per_frame)
    player_total = sum(player_per_frame)
    frames_with_default = sum(1 for n in default_per_frame if n > 0)
    frames_with_player = sum(1 for n in player_per_frame if n > 0)

    conclusion = (
        "第一版自训练 player_v1 在录播片段上不一定优于默认 YOLO person："
        f"默认 YOLO 共 {default_total} 个 person 框（{frames_with_default} 帧有检测），"
        f"player_v1 共 {player_total} 个 player 框（{frames_with_player} 帧有检测）。"
        "两者类别定义不同（COCO person vs 游戏 player），数值仅供离线对比参考。"
    )

    report = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "purpose": "Offline recorded-video analysis only. Not real-time game assist.",
        "scope": {
            "player_v1_is_player_model": True,
            "player_v1_is_not_enemy_model": True,
            "no_enemy_training": True,
            "no_realtime_assist": True,
            "no_voice_lab": True,
        },
        "disclaimer": (
            "player_v1 是 Delta force 数据集训练的 player 检测模型，不是 enemy 模型，"
            "不区分敌我。默认 YOLO 使用 COCO 预训练 yolov8n，仅保留 person 类。"
            "当前流程只做离线录播分析，不做实时辅助。"
        ),
        "conclusion": conclusion,
        "conclusion_summary": "第一版自训练模型不一定比默认 YOLO 强",
        "input_video": str(input_path.resolve()),
        "conf": conf,
        "device": device,
        "device_label": device_label(device),
        "width": width,
        "height": height,
        "fps": round(float(fps), 4),
        "total_frames": len(default_per_frame),
        "outputs": {
            "default_yolo": str(default_out.resolve()),
            "player_v1": str(player_out.resolve()),
            "side_by_side_compare": str(side_out.resolve()),
            "compare_report": str(report_path.resolve()),
        },
        "side_by_side_labels": {
            "left": "默认 YOLO person",
            "right": "自训练 player_v1",
        },
        "models": {
            "default_yolo": {
                "weights": str(default_weights),
                "classes": ["person"],
                "class_counts": dict(default_counts),
                "total_detections": default_total,
                "frames_with_detections": frames_with_default,
                "per_frame_detection_counts": default_per_frame,
            },
            "player_v1": {
                "weights": str(player_weights),
                "classes": list(player_names.values()) if isinstance(player_names, dict) else [],
                "class_counts": dict(player_counts),
                "total_detections": player_total,
                "frames_with_detections": frames_with_player,
                "per_frame_detection_counts": player_per_frame,
                "model_purpose": "In-game player detector. NOT enemy. NOT friend/foe.",
            },
        },
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    args = parse_args()
    input_path = Path(args.input).resolve()
    if not input_path.is_file():
        raise SystemExit(f"Input video not found: {input_path}")

    device = resolve_device(args.device)
    out_dir = Path(args.output_dir).resolve()

    print(f"Input:  {input_path}")
    print(f"Device: {device_label(device)}")
    print(f"Output: {out_dir}")
    print("Offline compare only — not real-time assist.")

    report = run_compare(input_path, out_dir, args.conf, device)

    print(f"OK: {report['outputs']['default_yolo']}")
    print(f"OK: {report['outputs']['player_v1']}")
    print(f"OK: {report['outputs']['side_by_side_compare']}")
    print(f"OK: {report['outputs']['compare_report']}")
    print(report["conclusion_summary"])
    print(report["conclusion"])


if __name__ == "__main__":
    main()
