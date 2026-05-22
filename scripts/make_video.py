#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from faster_whisper import WhisperModel

from common import ROOT, project_path


DEFAULT_INPUT = Path("input/raw01.mp4")
DEFAULT_TEXT = Path("output/raw01.txt")
DEFAULT_SRT = Path("output/raw01.srt")
DEFAULT_VIDEO = Path("output/final01.mp4")
DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"

MODES = {
    "normal": {
        "silence_threshold": "-40dB",
        "min_silence": 0.5,
        "keep_padding": 0.12,
    },
    "fast": {
        "silence_threshold": "-35dB",
        "min_silence": 0.35,
        "keep_padding": 0.08,
    },
    "aggressive": {
        "silence_threshold": "-30dB",
        "min_silence": 0.25,
        "keep_padding": 0.05,
    },
}


@dataclass(frozen=True)
class Segment:
    start: float
    end: float

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


@dataclass(frozen=True)
class TranscriptSegment:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str


def run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        check=check,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def require_binary(name: str) -> None:
    if shutil.which(name) is None:
        raise SystemExit(f"Missing required command: {name}. Install it first, for example: brew install ffmpeg")


def probe_duration(input_path: Path) -> float:
    result = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(input_path),
        ]
    )
    try:
        return float(result.stdout.strip())
    except ValueError as exc:
        raise SystemExit(f"Could not read duration from {input_path}") from exc


def format_timestamp(seconds: float, *, decimal: str = ",") -> str:
    total_ms = max(0, round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{decimal}{millis:03d}"


def parse_timestamp(value: str) -> float:
    hours, minutes, rest = value.split(":")
    seconds, millis = rest.split(",")
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000


def parse_srt(path: Path) -> list[Cue]:
    if not path.exists():
        raise SystemExit(f"Pre-cut subtitle file not found: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit(f"Pre-cut subtitle file is empty: {path}")
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", text):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 3 or "-->" not in lines[1]:
            continue
        start_text, end_text = [part.strip() for part in lines[1].split("-->", 1)]
        cues.append(Cue(parse_timestamp(start_text), parse_timestamp(end_text), "\n".join(lines[2:])))
    if not cues:
        raise SystemExit(f"No usable subtitles found in: {path}")
    return cues


def split_subtitle_text(text: str, max_chars: int = 24) -> list[str]:
    text = text.strip()
    if len(text) <= max_chars:
        return [text]
    parts = [part for part in re.split(r"([，。！？；、,.!?;])", text) if part]
    chunks: list[str] = []
    current = ""
    for part in parts:
        trial = current + part
        if len(trial) <= max_chars or not current:
            current = trial
        else:
            chunks.append(current.strip())
            current = part.strip()
    if current.strip():
        chunks.append(current.strip())
    if not chunks:
        return [text]
    lines: list[str] = []
    for chunk in chunks:
        if len(chunk) <= max_chars:
            lines.append(chunk)
        else:
            current = ""
            for token in re.findall(r"[A-Za-z0-9][A-Za-z0-9.+#_-]*|\s+|.", chunk):
                if token.isspace():
                    token = " " if current else ""
                trial = current + token
                if not current or len(trial) <= max_chars:
                    current = trial
                    continue
                lines.append(current.rstrip())
                current = token.lstrip()
                if len(current) > max_chars:
                    lines.extend(current[index : index + max_chars] for index in range(0, len(current), max_chars))
                    current = ""
            if current:
                lines.append(current.rstrip())
    return lines


def srt_block(index: int, start: float, end: float, text: str) -> str:
    return "\n".join(
        [
            str(index),
            f"{format_timestamp(start)} --> {format_timestamp(end)}",
            "\n".join(split_subtitle_text(text)),
        ]
    )


def write_transcript(input_path: Path, text_path: Path, srt_path: Path, model_name: str) -> list[TranscriptSegment]:
    print(f"Transcribing Chinese speech with faster-whisper model={model_name} ...")
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, info = model.transcribe(
        str(input_path),
        language="zh",
        vad_filter=True,
        beam_size=5,
    )

    text_lines: list[str] = []
    srt_blocks: list[str] = []
    transcript_segments: list[TranscriptSegment] = []
    for index, segment in enumerate(segments, start=1):
        text = segment.text.strip()
        if not text:
            continue
        text_lines.append(text)
        transcript_segments.append(TranscriptSegment(segment.start, segment.end, text))
        srt_blocks.append(srt_block(index, segment.start, segment.end, text))

    text_path.parent.mkdir(parents=True, exist_ok=True)
    srt_path.parent.mkdir(parents=True, exist_ok=True)
    text_path.write_text("\n".join(text_lines) + ("\n" if text_lines else ""), encoding="utf-8")
    srt_path.write_text("\n\n".join(srt_blocks) + ("\n" if srt_blocks else ""), encoding="utf-8")
    print(f"Detected language={info.language} probability={info.language_probability:.2f}")
    print(f"Wrote {text_path} and {srt_path}")
    return transcript_segments


def detect_silences(input_path: Path, threshold: str, min_duration: float) -> list[Segment]:
    print(f"Detecting silence with threshold={threshold}, min_duration={min_duration}s ...")
    result = run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(input_path),
            "-af",
            f"silencedetect=noise={threshold}:d={min_duration}",
            "-f",
            "null",
            "-",
        ],
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or "ffmpeg silencedetect failed")

    starts: list[float] = []
    silences: list[Segment] = []
    start_re = re.compile(r"silence_start:\s*([0-9.]+)")
    end_re = re.compile(r"silence_end:\s*([0-9.]+)")
    for line in result.stderr.splitlines():
        if match := start_re.search(line):
            starts.append(float(match.group(1)))
        elif match := end_re.search(line):
            end = float(match.group(1))
            start = starts.pop(0) if starts else end
            if end > start:
                silences.append(Segment(start, end))
    return silences


def merge_segments(segments: list[Segment]) -> list[Segment]:
    merged: list[Segment] = []
    for segment in sorted(segments, key=lambda item: item.start):
        if not merged or segment.start > merged[-1].end:
            merged.append(segment)
        else:
            previous = merged[-1]
            merged[-1] = Segment(previous.start, max(previous.end, segment.end))
    return merged


def apply_keep_padding(silences: list[Segment], duration: float, keep_padding: float) -> list[Segment]:
    cut_segments: list[Segment] = []
    for silence in silences:
        start = min(max(silence.start + keep_padding, 0.0), duration)
        end = min(max(silence.end - keep_padding, 0.0), duration)
        if end > start:
            cut_segments.append(Segment(start, end))
    return merge_segments(cut_segments)


def invert_silences(silences: list[Segment], duration: float, keep_padding: float) -> list[Segment]:
    cut_segments = apply_keep_padding(silences, duration, keep_padding)
    keep: list[Segment] = []
    cursor = 0.0
    for cut in cut_segments:
        if cut.start > cursor:
            keep.append(Segment(cursor, cut.start))
        cursor = max(cursor, cut.end)
    if cursor < duration:
        keep.append(Segment(cursor, duration))
    return [segment for segment in keep if segment.duration > 0.05]


def resolve_cut_settings(args: argparse.Namespace) -> dict[str, float | str]:
    settings = MODES[args.mode].copy()
    if args.silence_threshold is not None:
        settings["silence_threshold"] = args.silence_threshold
    if args.min_silence is not None:
        settings["min_silence"] = args.min_silence
    if args.keep_padding is not None:
        settings["keep_padding"] = args.keep_padding
    return settings


def build_filter(segments: list[Segment]) -> str:
    parts: list[str] = []
    labels: list[str] = []
    for index, segment in enumerate(segments):
        parts.append(
            f"[0:v]trim=start={segment.start:.3f}:end={segment.end:.3f},"
            f"setpts=PTS-STARTPTS[v{index}]"
        )
        parts.append(
            f"[0:a]atrim=start={segment.start:.3f}:end={segment.end:.3f},"
            f"asetpts=PTS-STARTPTS[a{index}]"
        )
        labels.append(f"[v{index}][a{index}]")

    parts.append(
        "".join(labels)
        + f"concat=n={len(segments)}:v=1:a=1[vcat][acat]"
    )
    parts.append(
        "[vcat]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,setsar=1,setdar=9/16,fps=30,format=yuv420p[vout]"
    )
    return ";".join(parts)


def map_time_to_cut(original_time: float, keep_segments: list[Segment]) -> float:
    output_cursor = 0.0
    for keep in keep_segments:
        if original_time <= keep.start:
            return output_cursor
        if keep.start <= original_time <= keep.end:
            return output_cursor + (original_time - keep.start)
        output_cursor += keep.duration
    return output_cursor


def write_cut_srt(transcript_segments: list[TranscriptSegment], keep_segments: list[Segment], final_srt_path: Path) -> None:
    blocks: list[str] = []
    index = 1
    for subtitle in transcript_segments:
        for keep in keep_segments:
            start = max(subtitle.start, keep.start)
            end = min(subtitle.end, keep.end)
            if end - start < 0.08:
                continue
            mapped_start = map_time_to_cut(start, keep_segments)
            mapped_end = map_time_to_cut(end, keep_segments)
            if mapped_end - mapped_start < 0.08:
                continue
            blocks.append(srt_block(index, mapped_start, mapped_end, subtitle.text))
            index += 1
    final_srt_path.parent.mkdir(parents=True, exist_ok=True)
    final_srt_path.write_text("\n\n".join(blocks) + ("\n" if blocks else ""), encoding="utf-8")
    print(f"Wrote cut-aligned subtitles: {final_srt_path}")


def map_cues_to_cut(cues: list[Cue], keep_segments: list[Segment]) -> tuple[list[Cue], list[str]]:
    mapped: list[Cue] = []
    warnings: list[str] = []
    for cue in cues:
        cue_parts: list[Cue] = []
        for keep in keep_segments:
            start = max(cue.start, keep.start)
            end = min(cue.end, keep.end)
            if end - start < 0.08:
                continue
            mapped_start = map_time_to_cut(start, keep_segments)
            mapped_end = map_time_to_cut(end, keep_segments)
            if mapped_end - mapped_start < 0.08:
                continue
            cue_parts.append(Cue(mapped_start, mapped_end, cue.text))
        if not cue_parts:
            warnings.append(f"Subtitle removed by cut: {cue.text}")
            continue
        if len(cue_parts) == 1:
            mapped.extend(cue_parts)
        else:
            mapped.append(Cue(cue_parts[0].start, cue_parts[-1].end, cue.text))
    return mapped, warnings


def write_cues_srt(cues: list[Cue], path: Path) -> None:
    blocks = [srt_block(index, cue.start, cue.end, cue.text) for index, cue in enumerate(cues, start=1)]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n\n".join(blocks) + ("\n" if blocks else ""), encoding="utf-8")


def removed_intervals(keep_segments: list[Segment], duration: float) -> list[Segment]:
    removed: list[Segment] = []
    cursor = 0.0
    for keep in keep_segments:
        if keep.start > cursor:
            removed.append(Segment(cursor, keep.start))
        cursor = max(cursor, keep.end)
    if cursor < duration:
        removed.append(Segment(cursor, duration))
    return [segment for segment in removed if segment.duration > 0.01]


def write_cut_plan(path: Path, duration: float, keep_segments: list[Segment]) -> None:
    final_duration = sum(segment.duration for segment in keep_segments)
    removed = removed_intervals(keep_segments, duration)
    payload = {
        "original_duration": round(duration, 3),
        "final_duration": round(final_duration, 3),
        "removed_duration": round(max(0.0, duration - final_duration), 3),
        "keep_intervals": [{"start": round(item.start, 3), "end": round(item.end, 3)} for item in keep_segments],
        "removed_intervals": [{"start": round(item.start, 3), "end": round(item.end, 3)} for item in removed],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_subtitle_report(path: Path, cues: list[Cue], final_duration: float, warnings: list[str]) -> str:
    overlaps: list[str] = []
    short: list[str] = []
    out_of_range: list[str] = []
    previous_end = 0.0
    for index, cue in enumerate(cues, start=1):
        if cue.start < previous_end - 0.001:
            overlaps.append(f"#{index} starts before previous cue ends: {cue.text}")
        if cue.end > final_duration + 0.05:
            out_of_range.append(f"#{index} exceeds video duration: {cue.text}")
        if cue.end - cue.start < 0.4:
            short.append(f"#{index} shorter than 0.4s: {cue.text}")
        previous_end = max(previous_end, cue.end)
    status = "PASS" if not overlaps and not out_of_range and not warnings else "FAIL"
    lines = [
        "# Subtitle Check Report",
        "",
        f"- Result: {status}",
        f"- Subtitle count: {len(cues)}",
        f"- Has overlap: {'yes' if overlaps else 'no'}",
        f"- Exceeds video duration: {'yes' if out_of_range else 'no'}",
        f"- Shorter than 0.4s: {len(short)}",
        f"- Abnormal mappings: {len(warnings)}",
        "",
    ]
    for title, items in [
        ("Overlaps", overlaps),
        ("Out of Range", out_of_range),
        ("Short Cues", short[:20]),
        ("Mapping Warnings", warnings),
    ]:
        lines.append(f"## {title}")
        lines.append("")
        lines.extend(f"- {item}" for item in items)
        if not items:
            lines.append("None.")
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return status


def render_video(input_path: Path, output_path: Path, segments: list[Segment]) -> None:
    if not segments:
        raise SystemExit("No non-silent video segments were found.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    filter_complex = build_filter(segments)
    base_cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-i",
        str(input_path),
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
        "-map",
        "[acat]",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(output_path),
    ]

    videotoolbox_cmd = base_cmd[:-1] + ["-c:v", "h264_videotoolbox", "-b:v", "8M", base_cmd[-1]]
    print(f"Rendering {output_path} with {len(segments)} kept segments ...")
    result = run(videotoolbox_cmd, check=False)
    if result.returncode == 0:
        return

    print("VideoToolbox encode failed, retrying with libx264 ...")
    libx264_cmd = base_cmd[:-1] + ["-c:v", "libx264", "-preset", "medium", "-crf", "20", base_cmd[-1]]
    fallback = run(libx264_cmd, check=False)
    if fallback.returncode != 0:
        raise SystemExit(fallback.stderr.strip() or result.stderr.strip() or "ffmpeg render failed")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Transcribe and auto-cut a Chinese short video.")
    parser.add_argument("--config", type=Path, default=None, help="Episode config path. Uses manual aligned subtitles when set.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Source video path.")
    parser.add_argument("--txt", type=Path, default=DEFAULT_TEXT, help="Transcript output path.")
    parser.add_argument("--srt", type=Path, default=DEFAULT_SRT, help="Subtitle output path.")
    parser.add_argument("--final-srt", type=Path, default=None, help="Cut-aligned subtitle output path.")
    parser.add_argument("--output", type=Path, default=DEFAULT_VIDEO, help="Final vertical video path.")
    parser.add_argument("--mode", choices=sorted(MODES), default="fast", help="Auto-cut preset: normal, fast, or aggressive.")
    parser.add_argument("--silence-threshold", default=None, help="Override ffmpeg silencedetect noise threshold.")
    parser.add_argument("--min-silence", type=float, default=None, help="Override minimum silence duration in seconds.")
    parser.add_argument("--keep-padding", type=float, default=None, help="Override seconds to keep around each detected pause.")
    parser.add_argument("--model", default="small", help="faster-whisper model name or local model path.")
    return parser.parse_args()


def load_config(path: Path) -> dict[str, object]:
    config_path = project_path(path)
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def config_output(config: dict[str, object], key: str, fallback: str) -> Path:
    outputs = config.get("outputs", {})
    if isinstance(outputs, dict):
        return project_path(outputs.get(key, fallback))
    return project_path(fallback)


def run_config_mode(args: argparse.Namespace) -> None:
    config = load_config(args.config or DEFAULT_CONFIG)
    episode = str(config.get("episode", "01")).zfill(2)
    cut = config.get("cut", {}) if isinstance(config.get("cut", {}), dict) else {}
    input_path = project_path(config.get("input", f"input/raw{episode}.mp4"))
    before_srt = config_output(config, "final_srt_before_cut", f"work/episode{episode}/final_subtitles_before_cut.srt")
    cut_plan = config_output(config, "cut_plan", f"work/episode{episode}/cut_plan.json")
    output_video = config_output(config, "final", f"output/final{episode}.mp4")
    output_srt = config_output(config, "final_srt", f"output/final{episode}.srt")
    work_after_srt = config_output(config, "final_srt_after_cut", f"work/episode{episode}/final_subtitles_after_cut.srt")
    subtitle_report = config_output(config, "subtitle_check_report", f"work/episode{episode}/subtitle_check_report.md")

    require_binary("ffmpeg")
    require_binary("ffprobe")
    if not input_path.exists():
        raise SystemExit(f"Input video not found: {input_path}")

    mode = str(args.mode or cut.get("mode", "fast"))
    settings = MODES[mode].copy()
    settings["silence_threshold"] = args.silence_threshold or cut.get("silence_threshold", settings["silence_threshold"])
    settings["min_silence"] = args.min_silence if args.min_silence is not None else cut.get("min_silence", settings["min_silence"])
    settings["keep_padding"] = args.keep_padding if args.keep_padding is not None else cut.get("keep_padding", settings["keep_padding"])

    duration = probe_duration(input_path)
    silences = detect_silences(input_path, str(settings["silence_threshold"]), float(settings["min_silence"]))
    keep_segments = invert_silences(silences, duration, float(settings["keep_padding"]))
    final_duration = sum(segment.duration for segment in keep_segments)
    write_cut_plan(cut_plan, duration, keep_segments)

    cues = parse_srt(before_srt)
    mapped_cues, warnings = map_cues_to_cut(cues, keep_segments)
    write_cues_srt(mapped_cues, output_srt)
    write_cues_srt(mapped_cues, work_after_srt)
    report_status = write_subtitle_report(subtitle_report, mapped_cues, final_duration, warnings)
    print("Auto-cut summary:")
    print(f"  mode: {mode}")
    print(f"  silence_threshold: {settings['silence_threshold']}")
    print(f"  min_silence: {float(settings['min_silence']):.2f}s")
    print(f"  keep_padding: {float(settings['keep_padding']):.2f}s")
    print(f"  original_duration: {duration:.2f}s")
    print(f"  final_duration: {final_duration:.2f}s")
    print(f"  removed_duration: {max(0.0, duration - final_duration):.2f}s")
    print(f"  kept_segments: {len(keep_segments)}")
    print(f"  cut_plan: {cut_plan}")
    print(f"  mapped_srt: {output_srt}")
    print(f"  mapped_work_srt: {work_after_srt}")
    print(f"  subtitle_report: {subtitle_report} ({report_status})")
    render_video(input_path, output_video, keep_segments)
    print(f"Done: {output_video}")


def main() -> None:
    args = parse_args()
    if args.config:
        run_config_mode(args)
        return
    require_binary("ffmpeg")
    require_binary("ffprobe")
    if not args.input.exists():
        raise SystemExit(f"Input video not found: {args.input}")

    transcript_segments = write_transcript(args.input, args.txt, args.srt, args.model)
    settings = resolve_cut_settings(args)
    silence_threshold = str(settings["silence_threshold"])
    min_silence = float(settings["min_silence"])
    keep_padding = float(settings["keep_padding"])
    duration = probe_duration(args.input)
    silences = detect_silences(args.input, silence_threshold, min_silence)
    keep_segments = invert_silences(silences, duration, keep_padding)
    kept = sum(segment.duration for segment in keep_segments)
    removed = max(0.0, duration - kept)
    print("Auto-cut summary:")
    print(f"  mode: {args.mode}")
    print(f"  silence_threshold: {silence_threshold}")
    print(f"  min_silence: {min_silence:.2f}s")
    print(f"  keep_padding: {keep_padding:.2f}s")
    print(f"  original_duration: {duration:.2f}s")
    print(f"  final_duration: {kept:.2f}s")
    print(f"  removed_duration: {removed:.2f}s")
    print(f"  kept_segments: {len(keep_segments)}")
    if args.final_srt:
        write_cut_srt(transcript_segments, keep_segments, args.final_srt)
    render_video(args.input, args.output, keep_segments)
    print(f"Done: {args.output}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
