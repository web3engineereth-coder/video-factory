#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from common import ROOT, project_path, require_binary


DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"


def load_config(path: Path) -> dict[str, Any]:
    config_path = project_path(path)
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check final publish outputs.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


def out(config: dict[str, Any], key: str, fallback: str) -> Path:
    return project_path(config.get("outputs", {}).get(key, fallback))


def ffprobe_json(path: Path, args: list[str]) -> dict[str, Any]:
    result = subprocess.run(
        ["ffprobe", "-v", "error", *args, "-of", "json", str(path)],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    return json.loads(result.stdout)


def duration(path: Path) -> float:
    data = ffprobe_json(path, ["-show_entries", "format=duration"])
    return float(data.get("format", {}).get("duration", 0.0))


def parse_timestamp(value: str) -> float:
    hours, minutes, rest = value.split(":")
    seconds, millis = rest.split(",")
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000


def srt_max_end(path: Path) -> float:
    if not path.exists():
        return -1
    max_end = 0.0
    for match in re.finditer(r"-->\s*(\d\d:\d\d:\d\d,\d\d\d)", path.read_text(encoding="utf-8")):
        max_end = max(max_end, parse_timestamp(match.group(1)))
    return max_end


def main() -> None:
    args = parse_args()
    require_binary("ffprobe")
    config = load_config(args.config)
    episode = str(config.get("episode", "01")).zfill(2)
    cover = out(config, "cover", f"output/cover{episode}.png")
    publish = out(config, "publish", f"output/final_publish{episode}.mp4")
    captioned = out(config, "captioned", f"output/final{episode}_captioned.mp4")
    endcard = out(config, "endcard", f"output/endcard{episode}.mp4")
    subtitles = out(config, "final_srt", f"output/final{episode}.srt")
    report = out(config, "publish_check_report", f"work/episode{episode}/publish_check_report.md")

    checks: list[tuple[str, bool, str]] = []
    checks.append(("cover_exists", cover.exists(), str(cover)))
    checks.append(("publish_exists", publish.exists(), str(publish)))
    checks.append(("subtitle_exists", subtitles.exists(), str(subtitles)))

    publish_duration = duration(publish) if publish.exists() else 0.0
    captioned_duration = duration(captioned) if captioned.exists() else 0.0
    endcard_duration = duration(endcard) if endcard.exists() else 0.0
    if publish.exists():
        streams = ffprobe_json(publish, ["-show_streams"]).get("streams", [])
        video = next((stream for stream in streams if stream.get("codec_type") == "video"), {})
        audio = [stream for stream in streams if stream.get("codec_type") == "audio"]
        checks.append(("video_size_1080x1920", video.get("width") == 1080 and video.get("height") == 1920, f"{video.get('width')}x{video.get('height')}"))
        checks.append(("has_audio", bool(audio), f"audio_streams={len(audio)}"))
    if subtitles.exists() and publish.exists():
        checks.append(("subtitles_within_video", srt_max_end(subtitles) <= publish_duration + 0.05, f"srt_end={srt_max_end(subtitles):.3f}, video={publish_duration:.3f}"))
    if captioned.exists() and endcard.exists() and publish.exists():
        expected = captioned_duration + endcard_duration
        checks.append(("endcard_appended", publish_duration >= expected - 0.35, f"publish={publish_duration:.3f}, expected={expected:.3f}"))

    status = "PASS" if all(item[1] for item in checks) else "FAIL"
    lines = ["# Publish Check Report", "", f"- Result: {status}", ""]
    for name, ok, detail in checks:
        lines.append(f"- {'PASS' if ok else 'FAIL'} {name}: {detail}")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Report: {report}")
    print(f"Result: {status}")
    if status != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
