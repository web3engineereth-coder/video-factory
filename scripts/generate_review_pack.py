#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from common import ROOT, project_path, require_binary, run


DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a local review pack for subtitle and publish QA.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


def load_config(path: Path) -> dict[str, Any]:
    config_path = project_path(path)
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def episode(config: dict[str, Any]) -> str:
    return str(config.get("episode", "01")).zfill(2)


def output_path(config: dict[str, Any], key: str, fallback: str) -> Path:
    return project_path(config.get("outputs", {}).get(key, fallback))


def ffprobe_duration(path: Path) -> float:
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
    return float(result.stdout.strip())


def render_preview_video(source: Path, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    base = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-i",
        str(source),
        "-vf",
        "scale=540:960:force_original_aspect_ratio=increase,crop=540:960,fps=30,format=yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
    ]
    result = run(base + ["-c:v", "h264_videotoolbox", "-b:v", "2M", str(output)], check=False)
    if result.returncode == 0:
        return
    fallback = run(base + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "24", str(output)], check=False)
    if fallback.returncode != 0:
        raise SystemExit(fallback.stderr.strip() or result.stderr.strip() or "Preview video generation failed")


def extract_frame(source: Path, timestamp: float, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{timestamp:.3f}",
            "-i",
            str(source),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(output),
        ],
        cwd=ROOT,
        check=True,
    )


def copy_if_exists(paths: list[Path], destination: Path) -> list[Path]:
    copied: list[Path] = []
    destination.mkdir(parents=True, exist_ok=True)
    for path in paths:
        if not path.exists():
            continue
        target = destination / path.name
        if path.resolve() != target.resolve():
            shutil.copyfile(path, target)
        copied.append(target)
    return copied


def load_alignment(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise SystemExit(f"Alignment file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def write_alignment_review(config: dict[str, Any], rows: list[dict[str, Any]], output: Path) -> None:
    min_confidence = float(config.get("alignment", {}).get("min_confidence", 0.72))
    config_path = f"content/episodes/episode{episode(config)}.json"
    manual_fix_path = f"work/episode{episode(config)}/alignment_manual_fix.json"
    status_counts = Counter(str(row.get("status", "unknown")) for row in rows)
    candidates = [
        row for row in rows
        if row.get("status") != "ok" or float(row.get("confidence", 0.0)) < min_confidence
    ]
    lines = [
        "# Alignment Review",
        "",
        f"- Episode: {episode(config)}",
        f"- Total segments: {len(rows)}",
        f"- Status counts: {dict(status_counts)}",
        f"- Review candidates: {len(candidates)}",
        "",
        "## How To Fix",
        "",
        f"If a segment is visibly off, edit `{manual_fix_path}`, then rerun:",
        "",
        "```bash",
        f"uv run scripts/pipeline.py --config {config_path} --stage publish",
        "```",
        "",
        "## Review Candidates",
    ]
    if not candidates:
        lines += ["", "None. Alignment is clean enough for publish review."]
    for row in candidates:
        start = float(row.get("start", 0.0))
        end = float(row.get("end", 0.0))
        lines += [
            "",
            f"### Segment {row.get('script_index')} - {row.get('status')} - {float(row.get('confidence', 0.0)):.3f}",
            "",
            f"- Time: `{start:.3f}s -> {end:.3f}s`",
            f"- Manual script: {row.get('script_text', '')}",
            f"- Whisper text: {row.get('whisper_text', '')}",
            f"- Context window: `{max(0.0, start - 2):.3f}s -> {end + 2:.3f}s`",
            "",
            "Manual fix template:",
            "",
            "```json",
            json.dumps(
                {
                    "script_index": row.get("script_index"),
                    "start": round(start, 3),
                    "end": round(end, 3),
                    "note": "adjust after visual/audio review",
                },
                ensure_ascii=False,
                indent=2,
            ),
            "```",
        ]
    lines += [
        "",
        "## Full Segment Map",
        "",
        "| # | Status | Confidence | Time | Manual Script |",
        "|---:|---|---:|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row.get('script_index')} | {row.get('status')} | "
            f"{float(row.get('confidence', 0.0)):.3f} | "
            f"{float(row.get('start', 0.0)):.3f}-{float(row.get('end', 0.0)):.3f}s | "
            f"{str(row.get('script_text', '')).replace('|', '｜')} |"
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def frame_times(captioned_duration: float, publish_duration: float, endcard_start: float) -> list[tuple[str, float]]:
    times = [
        ("01_start_1s.jpg", 1.0),
        ("02_early_5s.jpg", 5.0),
        ("03_middle.jpg", captioned_duration * 0.5),
        ("04_late.jpg", max(1.0, captioned_duration - 4.0)),
        ("05_endcard_start.jpg", min(max(0.0, endcard_start + 0.10), publish_duration - 0.1)),
        ("06_endcard_mid.jpg", min(max(0.0, endcard_start + 0.70), publish_duration - 0.1)),
    ]
    return [(name, max(0.0, min(time, publish_duration - 0.1))) for name, time in times]


def write_index(review_dir: Path, copied_reports: list[Path], frames: list[Path], preview_video: Path, alignment_review: Path) -> None:
    lines = [
        "# Episode Review Pack",
        "",
        "## Main Files",
        "",
        f"- Alignment review: `{alignment_review.name}`",
        f"- Preview video: `{preview_video.name}`",
        "- Frames: `frames/`",
        "",
        "## Reports",
    ]
    if copied_reports:
        lines.extend(f"- `{path.name}`" for path in copied_reports)
    else:
        lines.append("- No report files copied.")
    lines += ["", "## Frames"]
    lines.extend(f"- `frames/{path.name}`" for path in frames)
    (review_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    require_binary("ffmpeg")
    require_binary("ffprobe")
    config = load_config(args.config)
    ep = episode(config)
    review_dir = output_path(config, "review_dir", f"work/episode{ep}/review")
    alignment_path = output_path(config, "alignment", f"work/episode{ep}/alignment.json")
    alignment_review = output_path(config, "alignment_review", f"work/episode{ep}/review/alignment_review.md")
    preview_video = output_path(config, "preview_video", f"work/episode{ep}/review/preview_captioned.mp4")
    captioned = output_path(config, "captioned", f"output/final{ep}_captioned.mp4")
    publish = output_path(config, "publish", f"output/final_publish{ep}.mp4")
    endcard = output_path(config, "endcard", f"output/endcard{ep}.mp4")
    if not captioned.exists():
        raise SystemExit(f"Captioned video not found: {captioned}")
    if not publish.exists():
        raise SystemExit(f"Publish video not found: {publish}")
    review_dir.mkdir(parents=True, exist_ok=True)
    rows = load_alignment(alignment_path)
    write_alignment_review(config, rows, alignment_review)
    render_preview_video(captioned, preview_video)
    captioned_duration = ffprobe_duration(captioned)
    publish_duration = ffprobe_duration(publish)
    endcard_duration = ffprobe_duration(endcard) if endcard.exists() else 0.0
    endcard_start = max(0.0, publish_duration - endcard_duration)
    frames_dir = review_dir / "frames"
    frames: list[Path] = []
    for name, timestamp in frame_times(captioned_duration, publish_duration, endcard_start):
        source = publish if "endcard" in name else captioned
        frame_path = frames_dir / name
        extract_frame(source, timestamp, frame_path)
        frames.append(frame_path)
    reports = copy_if_exists(
        [
            output_path(config, "alignment_report", f"work/episode{ep}/alignment_report.md"),
            output_path(config, "subtitle_check_report", f"work/episode{ep}/subtitle_check_report.md"),
            output_path(config, "cover_check_report", f"work/episode{ep}/cover_check_report.md"),
            output_path(config, "publish_check_report", f"work/episode{ep}/publish_check_report.md"),
        ],
        review_dir / "reports",
    )
    write_index(review_dir, reports, frames, preview_video, alignment_review)
    print(f"Review pack: {review_dir}")
    print(f"Alignment review: {alignment_review}")
    print(f"Preview video: {preview_video}")
    print(f"Frames: {frames_dir}")


if __name__ == "__main__":
    main()
