#!/usr/bin/env python
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from utils_audio import display_path, load_config, project_path, require_binary, run


VIDEO_EXTS = {".mp4", ".mov", ".mkv"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Batch extract wav audio from input/videos/.")
    parser.add_argument("--force", action="store_true", help="Re-extract audio even if output already exists.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_config()
    require_binary("ffmpeg")

    input_dir = project_path(config.get("paths", {}).get("input_videos_dir", "input/videos"))
    output_dir = project_path(config.get("paths", {}).get("raw_audio_dir", "samples/raw_audio"))
    sample_rate = int(config.get("audio", {}).get("sample_rate", 44100))
    channels = int(config.get("audio", {}).get("channels", 1))

    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    videos = sorted(path for path in input_dir.iterdir() if path.is_file() and path.suffix.lower() in VIDEO_EXTS)
    if not videos:
        print(f"WARNING: no input videos found in {display_path(input_dir)}")
        return

    for video_path in videos:
        output_path = output_dir / f"{video_path.stem}.wav"
        if output_path.exists() and not args.force:
            print(f"SKIP: {display_path(output_path)}")
            continue
        cmd = [
            "ffmpeg",
            "-y" if args.force else "-n",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            str(channels),
            "-ar",
            str(sample_rate),
            "-c:a",
            "pcm_s16le",
            str(output_path),
        ]
        result = run(cmd)
        if result.returncode != 0:
            raise SystemExit(result.stderr.strip() or f"ffmpeg failed for {video_path}")
        print(f"OK: {display_path(output_path)}")


if __name__ == "__main__":
    main()
