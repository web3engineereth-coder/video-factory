#!/usr/bin/env python
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract your own reference voice sample from a video folder.")
    parser.add_argument("video_dir", type=Path, help="Path like videos/2026-05-18 ChatGPT Plus 免费了 先别激动.")
    parser.add_argument("--start", required=True, help="Start time in HH:MM:SS.")
    parser.add_argument("--duration", required=True, help="Duration in HH:MM:SS.")
    parser.add_argument("--output", required=True, help="Output wav path, for example assets/voice/my_ref.wav.")
    parser.add_argument("--force", action="store_true", help="Overwrite output if it already exists.")
    return parser.parse_args()


def project_path(path: Path | str) -> Path:
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


def display_path(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def parse_timecode(value: str) -> float:
    parts = value.strip().split(":")
    if len(parts) != 3:
        raise SystemExit(f"Invalid time value: {value}. Expected HH:MM:SS.")
    try:
        hours, minutes, seconds = (int(part) for part in parts)
    except ValueError as exc:
        raise SystemExit(f"Invalid time value: {value}. Expected HH:MM:SS.") from exc
    return float(hours * 3600 + minutes * 60 + seconds)


def require_binary(name: str) -> None:
    if shutil.which(name) is None:
        raise SystemExit(f"Missing required command: {name}. Install it first, for example: brew install ffmpeg")


def normalize_peak(audio: np.ndarray) -> np.ndarray:
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak <= 1e-9:
        return audio
    return audio * (0.95 / peak)


def main() -> None:
    args = parse_args()
    require_binary("ffmpeg")

    video_dir = project_path(args.video_dir)
    raw_path = video_dir / "raw.mp4"
    output_path = project_path(args.output)
    if not raw_path.exists():
        raise SystemExit(f"Missing raw video: {raw_path}")
    if output_path.exists() and not args.force:
        raise SystemExit(f"Output already exists: {output_path}. Re-run with --force to overwrite.")

    start_seconds = parse_timecode(args.start)
    duration_seconds = parse_timecode(args.duration)
    if duration_seconds <= 0:
        raise SystemExit("Duration must be greater than 0.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{start_seconds:.3f}",
        "-t",
        f"{duration_seconds:.3f}",
        "-i",
        str(raw_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "44100",
        "-af",
        "loudnorm",
        "-c:a",
        "pcm_s16le",
        str(output_path),
    ]
    result = subprocess.run(cmd, cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or "ffmpeg voice extraction failed.")
    print(f"created: {display_path(output_path)}")


if __name__ == "__main__":
    main()
