#!/usr/bin/env python3
"""Batch pipeline: YOLO (if needed) -> voiceover script -> edit -> final.mp4 per video."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from pipeline_common import (
    PROJECT_ROOT,
    discover_videos,
    has_yolo_outputs,
    input_dir,
    migrate_legacy_yolo,
    slot_output_dir,
)

SCRIPTS = Path(__file__).resolve().parent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run full delta-yolo-analysis pipeline.")
    parser.add_argument("--model", default="yolov8n.pt")
    parser.add_argument("--conf", type=float, default=0.35)
    parser.add_argument("--device", default="mps")
    parser.add_argument("--speed", type=float, default=1.15)
    parser.add_argument("--skip-yolo", action="store_true")
    parser.add_argument("--skip-edit", action="store_true")
    return parser.parse_args()


def run_step(cmd: list[str]) -> None:
    print("\n>>", " ".join(cmd))
    subprocess.run(cmd, cwd=PROJECT_ROOT, check=True)


def process_slot(
    slot: str,
    video_path: Path,
    *,
    model: str,
    conf: float,
    device: str,
    speed: float,
    skip_yolo: bool,
    skip_edit: bool,
) -> None:
    out_dir = slot_output_dir(slot)
    out_dir.mkdir(parents=True, exist_ok=True)

    migrate_legacy_yolo(slot, video_path, out_dir)

    annotated = out_dir / "annotated.mp4"
    report = out_dir / "report.json"

    print(f"\n=== {slot}: {video_path.name} ===")

    if skip_yolo or has_yolo_outputs(out_dir):
        if has_yolo_outputs(out_dir):
            print(f"SKIP YOLO: {annotated} already exists")
        else:
            print("SKIP YOLO: --skip-yolo and no annotated.mp4")
    else:
        run_step(
            [
                sys.executable,
                str(SCRIPTS / "analyze_video.py"),
                "--input",
                str(video_path),
                "--output",
                str(annotated),
                "--report",
                str(report),
                "--model",
                model,
                "--conf",
                str(conf),
                "--device",
                device,
            ]
        )

    if not report.is_file() and annotated.is_file():
        print(f"NOTE: {report} missing (YOLO was skipped); voiceover will use defaults.")

    run_step(
        [
            sys.executable,
            str(SCRIPTS / "make_voiceover.py"),
            "--video",
            str(video_path),
            "--report",
            str(report),
            "--output-dir",
            str(out_dir),
            "--slot",
            slot,
        ]
    )

    if skip_edit:
        print(f"SKIP EDIT for {slot}")
        return

    voiceover = out_dir / "voiceover.wav"
    run_step(
        [
            sys.executable,
            str(SCRIPTS / "edit_delta_video.py"),
            "--input",
            str(video_path),
            "--annotated",
            str(annotated),
            "--output",
            str(out_dir / "final.mp4"),
            "--voiceover",
            str(voiceover),
            "--speed",
            str(speed),
        ]
    )


def main() -> None:
    args = parse_args()
    videos = discover_videos()
    if not videos:
        raise SystemExit(
            "No input videos found. Place files in input/, e.g.:\n"
            "  input/video_01.mp4\n"
            "  input/video_02.mp4"
        )

    print(f"Found {len(videos)} video(s):")
    for slot, path in videos:
        display = path.name
        for candidate in input_dir().glob(f"{slot}.*"):
            if candidate.suffix in {".mp4", ".mov", ".mkv"}:
                display = candidate.name
                break
        print(f"  {slot} <- {display}")

    for slot, path in videos:
        process_slot(
            slot,
            path,
            model=args.model,
            conf=args.conf,
            device=args.device,
            speed=args.speed,
            skip_yolo=args.skip_yolo,
            skip_edit=args.skip_edit,
        )

    print("\n=== Pipeline complete ===")
    for slot, _ in videos:
        out = slot_output_dir(slot)
        final = out / "final.mp4"
        status = "OK" if final.is_file() else "MISSING"
        print(f"  [{status}] {final}")


if __name__ == "__main__":
    main()
