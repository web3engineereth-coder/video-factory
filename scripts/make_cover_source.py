#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat


ROOT = Path(__file__).resolve().parents[1]
FRAME_TIMES = [1.0, 2.0, 3.0, 5.0, 8.0]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract the clearest cover_source.png from raw.mp4.")
    parser.add_argument("video_dir", type=Path, help="Path like videos/2026-05-18 ChatGPT Plus 免费了 先别激动.")
    return parser.parse_args()


def project_path(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


def display_path(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def require_binary(name: str) -> None:
    if shutil.which(name) is None:
        raise SystemExit(f"Missing required command: {name}. Install it first, for example: brew install ffmpeg")


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)


def probe_duration(path: Path) -> float:
    result = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    )
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or f"Could not probe video: {path}")
    try:
        return max(0.1, float(result.stdout.strip()))
    except ValueError as exc:
        raise SystemExit(f"Could not read duration from {path}") from exc


def extract_frame(raw_path: Path, timestamp: float, output_path: Path) -> bool:
    result = run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{timestamp:.3f}",
            "-i",
            str(raw_path),
            "-frames:v",
            "1",
            str(output_path),
        ]
    )
    return result.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0


def brightness_score(image: Image.Image) -> float:
    gray = image.convert("L")
    return float(ImageStat.Stat(gray).mean[0])


def sharpness_score(image: Image.Image) -> float:
    gray = image.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)
    return float(ImageStat.Stat(edges).var[0])


def face_score(_image: Image.Image) -> float:
    # Optional face detection can be added later without changing this script's interface.
    return 0.0


def frame_score(path: Path) -> tuple[float, float, float]:
    with Image.open(path) as image:
        brightness = brightness_score(image)
        sharpness = sharpness_score(image)
        face = face_score(image)
    if brightness < 35 or brightness > 225:
        return (-1.0, sharpness, brightness)
    if sharpness < 40:
        return (-1.0, sharpness, brightness)
    return (sharpness + face * 1000, sharpness, brightness)


def update_meta(video_dir: Path, selected_time: float) -> None:
    meta_path = video_dir / "meta.json"
    if not meta_path.exists():
        return
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return
    if meta.get("cover_frame_time") in (None, "auto"):
        meta["cover_frame_time"] = round(selected_time, 3)
        meta.setdefault("green_screen_enabled", False)
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    require_binary("ffmpeg")
    require_binary("ffprobe")

    video_dir = project_path(args.video_dir)
    raw_path = video_dir / "raw.mp4"
    output_path = video_dir / "cover_source.png"
    if not raw_path.exists():
        raise SystemExit(f"Missing raw video: {raw_path}")

    duration = probe_duration(raw_path)
    times = [time for time in FRAME_TIMES if time < duration]
    times.append(max(0.1, duration * 0.2))
    times = sorted(set(round(min(duration - 0.05, max(0.1, time)), 3) for time in times))

    candidates: list[tuple[float, float, Path]] = []
    with tempfile.TemporaryDirectory(prefix="cover-source-") as temp_dir:
        temp_path = Path(temp_dir)
        for index, timestamp in enumerate(times, start=1):
            frame_path = temp_path / f"frame_{index:02d}.png"
            if not extract_frame(raw_path, timestamp, frame_path):
                continue
            score, _sharpness, _brightness = frame_score(frame_path)
            candidates.append((score, timestamp, frame_path))
        if not candidates:
            raise SystemExit(f"Could not extract a usable frame from: {raw_path}")
        candidates.sort(key=lambda item: item[0], reverse=True)
        _score, selected_time, selected_frame = candidates[0]
        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(selected_frame, output_path)
        update_meta(video_dir, selected_time)

    print(f"created: {display_path(output_path)}")


if __name__ == "__main__":
    main()
