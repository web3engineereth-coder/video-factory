#!/usr/bin/env python
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_HEADINGS = ["标题", "封面文案", "标签", "发布文案", "置顶评论"]


@dataclass(frozen=True)
class SubtitleSegment:
    start: float
    end: float
    text: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate subtitles.srt from speech or script.md.")
    parser.add_argument("video_dir", type=Path, help="Path like videos/2026-05-18 ChatGPT Plus 免费了 先别激动.")
    parser.add_argument(
        "--mode",
        choices=["auto", "whisper", "script"],
        default="auto",
        help="Subtitle generation mode. Default: auto.",
    )
    parser.add_argument("--model", default="small", help="faster-whisper model name. Default: small.")
    parser.add_argument(
        "--script-overlay",
        action="store_true",
        help="Use script.md text to rewrite whisper subtitle text while keeping whisper timing.",
    )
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


def section_text(markdown: str, heading: str) -> str:
    pattern = re.compile(rf"^#\s*{re.escape(heading)}\s*$", re.MULTILINE)
    match = pattern.search(markdown)
    if not match:
        return ""
    start = match.end()
    next_heading = re.search(r"^#\s+", markdown[start:], re.MULTILINE)
    end = start + next_heading.start() if next_heading else len(markdown)
    return markdown[start:end].strip()


def transcript_from_script(path: Path) -> str:
    if not path.exists():
        return ""
    markdown = path.read_text(encoding="utf-8")
    transcript = section_text(markdown, "逐字稿")
    if transcript:
        return transcript
    lines = []
    for raw_line in markdown.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if any(line.startswith(f"{heading}：") for heading in SCRIPT_HEADINGS):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"[ \t]+", " ", text.strip())
    if not text:
        return []
    pieces: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = re.split(r"(?<=[。！？!?])\s*", line)
        pieces.extend(part.strip() for part in parts if part.strip())
    return pieces


def split_script_units(text: str) -> list[str]:
    units: list[str] = []
    for line in text.splitlines():
        line = re.sub(r"[ \t]+", " ", line.strip())
        if line:
            units.append(line)
    return units


def format_timestamp(seconds: float) -> str:
    total_ms = max(0, round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def write_srt(path: Path, segments: list[SubtitleSegment]) -> None:
    if not segments:
        path.write_text("", encoding="utf-8")
        return
    blocks = []
    for index, segment in enumerate(segments, start=1):
        end = max(segment.end, segment.start + 0.3)
        blocks.append(
            "\n".join(
                [
                    str(index),
                    f"{format_timestamp(segment.start)} --> {format_timestamp(end)}",
                    segment.text,
                ]
            )
        )
    path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


def segments_from_script(sentences: list[str], duration: float) -> list[SubtitleSegment]:
    if not sentences:
        return []
    slot = duration / len(sentences)
    segments: list[SubtitleSegment] = []
    for index, sentence in enumerate(sentences, start=1):
        start = (index - 1) * slot
        end = min(duration, index * slot)
        if end <= start:
            end = start + 0.5
        segments.append(SubtitleSegment(start=start, end=end, text=sentence))
    return segments


def group_script_units(units: list[str], target_count: int) -> list[str]:
    if not units:
        return []
    if target_count <= 1:
        return ["".join(units)]
    if len(units) <= target_count:
        return units

    total_chars = sum(len(unit) for unit in units)
    cumulative = [0]
    for unit in units:
        cumulative.append(cumulative[-1] + len(unit))

    groups: list[str] = []
    start = 0
    for group_index in range(target_count):
        groups_left = target_count - group_index
        if groups_left == 1:
            groups.append("".join(units[start:]))
            break
        min_end = start + 1
        max_end = len(units) - (groups_left - 1)
        target_chars = total_chars * (group_index + 1) / target_count
        end = min_end
        while end < max_end and cumulative[end] < target_chars:
            end += 1
        groups.append("".join(units[start:end]))
        start = end
    return groups


def apply_script_text_to_whisper_segments(
    whisper_segments: list[SubtitleSegment],
    script_text: str,
) -> list[SubtitleSegment]:
    units = split_script_units(script_text)
    if not units:
        return whisper_segments
    grouped = group_script_units(units, len(whisper_segments))
    if len(grouped) != len(whisper_segments):
        return whisper_segments
    return [
        SubtitleSegment(start=segment.start, end=segment.end, text=text)
        for segment, text in zip(whisper_segments, grouped, strict=True)
        if text.strip()
    ]


def transcribe_with_whisper(raw_path: Path, model_name: str) -> list[SubtitleSegment]:
    from faster_whisper import WhisperModel

    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    raw_segments, _info = model.transcribe(str(raw_path), language="zh", vad_filter=True, beam_size=5)
    segments: list[SubtitleSegment] = []
    for segment in raw_segments:
        text = segment.text.strip()
        if not text:
            continue
        segments.append(SubtitleSegment(start=float(segment.start), end=float(segment.end), text=text))
    return segments


def main() -> None:
    args = parse_args()
    require_binary("ffprobe")
    video_dir = project_path(args.video_dir)
    raw_path = video_dir / "raw.mp4"
    script_path = video_dir / "script.md"
    output_path = video_dir / "subtitles.srt"
    if not raw_path.exists():
        raise SystemExit(f"Missing raw video: {raw_path}")

    duration = probe_duration(raw_path)
    used_mode = "script"
    segments: list[SubtitleSegment] = []
    transcript = transcript_from_script(script_path)

    if args.mode in {"auto", "whisper"}:
        try:
            segments = transcribe_with_whisper(raw_path, args.model)
            if segments and transcript and args.script_overlay:
                segments = apply_script_text_to_whisper_segments(segments, transcript)
            used_mode = "whisper"
        except Exception as exc:
            if args.mode == "whisper":
                raise SystemExit(f"Whisper subtitle generation failed: {exc}") from exc
            print(f"warning: whisper subtitles unavailable, fallback to script timing ({exc})")

    if not segments:
        sentences = split_sentences(transcript)
        segments = segments_from_script(sentences, duration)
        used_mode = "script"

    write_srt(output_path, segments)
    print(f"created: {display_path(output_path)} ({used_mode})")


if __name__ == "__main__":
    main()
