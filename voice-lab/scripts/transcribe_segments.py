#!/usr/bin/env python
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from utils_audio import display_path, load_config, project_path, probe_duration


SUPPORTED_PROVIDERS = {"none", "manual", "whisper", "funasr", "existing_subtitles"}
TIME_PATTERN = re.compile(
    r"(?P<h>\d{2}):(?P<m>\d{2}):(?P<s>\d{2})[,.](?P<ms>\d{3})\s+-->\s+"
    r"(?P<h2>\d{2}):(?P<m2>\d{2}):(?P<s2>\d{2})[,.](?P<ms2>\d{3})"
)


@dataclass(frozen=True)
class SubtitleCue:
    start: float
    end: float
    text: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create transcripts.csv from selected voice segments.")
    parser.add_argument(
        "--provider",
        choices=sorted(SUPPORTED_PROVIDERS),
        help="Transcript provider. Defaults to config.yaml transcribe.provider.",
    )
    parser.add_argument("--force", action="store_true", help="Rewrite transcripts.csv from provider output.")
    return parser.parse_args()


def load_existing_rows(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != ["filename", "text"]:
            raise SystemExit(
                f"Invalid CSV header in {display_path(path)}. Expected exactly: filename,text"
            )
        return {str(row.get("filename", "")).strip(): str(row.get("text", "")).strip() for row in reader}


def write_csv(path: Path, rows: list[tuple[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["filename", "text"])
        writer.writerows(rows)


def validate_manual_csv(path: Path, selected_files: list[Path]) -> None:
    entries = load_existing_rows(path)
    if not path.exists():
        raise SystemExit(
            f"Manual transcript mode requires {display_path(path)}.\n"
            "NEXT STEP: create the CSV with header `filename,text` and fill accurate transcripts."
        )
    missing = [path.name for path in selected_files if path.name not in entries]
    if missing:
        print(
            f"WARNING: {len(missing)} selected segment(s) do not have transcript rows yet in {display_path(path)}."
        )
    else:
        print(f"OK: manual transcript file looks complete: {display_path(path)}")


def load_manifest(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(
            f"Segment manifest not found: {display_path(path)}\n"
            "NEXT STEP: rerun `python scripts/split_audio.py --force` first."
        )
    return json.loads(path.read_text(encoding="utf-8"))


def parse_timestamp(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def parse_srt(path: Path) -> list[SubtitleCue]:
    blocks = re.split(r"\n\s*\n", path.read_text(encoding="utf-8").replace("\r\n", "\n").strip())
    cues: list[SubtitleCue] = []
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        time_line = lines[1] if lines[0].isdigit() and len(lines) >= 2 else lines[0]
        text_lines = lines[2:] if lines[0].isdigit() and len(lines) >= 3 else lines[1:]
        match = TIME_PATTERN.match(time_line)
        if not match:
            continue
        text = " ".join(text_lines).strip()
        if not text:
            continue
        cues.append(
            SubtitleCue(
                start=parse_timestamp(match["h"], match["m"], match["s"], match["ms"]),
                end=parse_timestamp(match["h2"], match["m2"], match["s2"], match["ms2"]),
                text=text,
            )
        )
    return cues


def overlap_seconds(start_a: float, end_a: float, start_b: float, end_b: float) -> float:
    return max(0.0, min(end_a, end_b) - max(start_a, start_b))


def join_texts(parts: list[str]) -> str:
    seen: list[str] = []
    for part in parts:
        part = re.sub(r"\s+", "", part)
        if part and part not in seen:
            seen.append(part)
    return "".join(seen)


def find_subtitle_candidates(search_dirs: list[Path]) -> list[tuple[Path, Path]]:
    candidates: list[tuple[Path, Path]] = []
    for base_dir in search_dirs:
        if not base_dir.exists():
            continue
        for subtitle_path in sorted(base_dir.glob("*/subtitles.srt")):
            raw_video = subtitle_path.parent / "raw.mp4"
            if raw_video.exists():
                candidates.append((raw_video, subtitle_path))
    return candidates


def match_sources_by_duration(raw_audio_dir: Path, search_dirs: list[Path]) -> dict[str, dict]:
    audio_files = sorted(raw_audio_dir.glob("*.wav"))
    candidates = find_subtitle_candidates(search_dirs)
    if not candidates:
        raise SystemExit(
            "No subtitle candidates were found under configured subtitle_search_dirs.\n"
            "NEXT STEP: add directories with `*/subtitles.srt` and `raw.mp4` into config.yaml."
        )

    mappings: dict[str, dict] = {}
    for audio_path in audio_files:
        audio_duration = probe_duration(audio_path)
        scored = []
        for raw_video, subtitle_path in candidates:
            video_duration = probe_duration(raw_video)
            scored.append(
                {
                    "diff_seconds": round(abs(audio_duration - video_duration), 6),
                    "video_dir": raw_video.parent.name,
                    "raw_video": raw_video,
                    "subtitle_path": subtitle_path,
                    "video_duration": video_duration,
                }
            )
        scored.sort(key=lambda item: item["diff_seconds"])
        best = scored[0]
        if best["diff_seconds"] > 0.5:
            raise SystemExit(
                f"Could not safely match subtitles for {display_path(audio_path)}. "
                f"Best duration gap is {best['diff_seconds']:.3f}s."
            )
        mappings[audio_path.name] = {
            "source_audio": audio_path.name,
            "audio_duration": round(audio_duration, 6),
            "matched_video_dir": best["video_dir"],
            "matched_raw_video": display_path(best["raw_video"]),
            "matched_subtitles": display_path(best["subtitle_path"]),
            "diff_seconds": best["diff_seconds"],
            "runner_up_diff_seconds": scored[1]["diff_seconds"] if len(scored) > 1 else None,
        }
    return mappings


def build_rows_from_subtitles(
    manifest: list[dict],
    mappings: dict[str, dict],
) -> tuple[list[tuple[str, str]], dict]:
    cues_cache: dict[str, list[SubtitleCue]] = {}
    rows: list[tuple[str, str]] = []
    unmatched_segments: list[str] = []

    for entry in manifest:
        source_audio = str(entry["source_audio"])
        segment_file = str(entry["segment_file"])
        mapping = mappings.get(source_audio)
        if mapping is None:
            rows.append((segment_file, ""))
            unmatched_segments.append(segment_file)
            continue

        subtitle_path = project_path(mapping["matched_subtitles"])
        if subtitle_path.as_posix() not in cues_cache:
            cues_cache[subtitle_path.as_posix()] = parse_srt(subtitle_path)
        cues = cues_cache[subtitle_path.as_posix()]

        start = float(entry["start_seconds"])
        end = float(entry["end_seconds"])
        matched_texts = [
            cue.text
            for cue in cues
            if overlap_seconds(start, end, cue.start, cue.end) >= 0.12
        ]
        text = join_texts(matched_texts)
        if not text:
            unmatched_segments.append(segment_file)
        rows.append((segment_file, text))

    report = {
        "matched_sources": list(mappings.values()),
        "total_segments": len(manifest),
        "segments_with_text": sum(1 for _, text in rows if text),
        "segments_without_text": len(unmatched_segments),
        "unmatched_segments": unmatched_segments,
    }
    return rows, report


def main() -> None:
    args = parse_args()
    config = load_config()
    paths = config.get("paths", {})
    selected_dir = project_path(paths.get("selected_dir", "samples/selected"))
    raw_audio_dir = project_path(paths.get("raw_audio_dir", "samples/raw_audio"))
    segments_dir = project_path(paths.get("segments_dir", "samples/segments"))
    manifest_path = segments_dir / "manifest.json"
    output_csv = project_path(
        config.get("transcribe", {}).get("output_csv")
        or paths.get("transcripts_csv", "dataset/transcripts.csv")
    )
    report_path = project_path("dataset/subtitle_match_report.json")
    provider = str(args.provider or config.get("transcribe", {}).get("provider", "none")).strip().lower()
    if provider not in SUPPORTED_PROVIDERS:
        raise SystemExit(f"Unsupported transcript provider: {provider}")

    selected_dir.mkdir(parents=True, exist_ok=True)
    selected_files = sorted(path for path in selected_dir.glob("*.wav"))
    if not selected_files:
        print(f"WARNING: no selected wav segments found in {display_path(selected_dir)}")
        return

    if provider == "none":
        existing = load_existing_rows(output_csv) if output_csv.exists() and not args.force else {}
        rows = [(path.name, existing.get(path.name, "")) for path in selected_files]
        write_csv(output_csv, rows)
        print(f"OK: wrote transcript template -> {display_path(output_csv)}")
        print("WARNING: transcripts are blank. Training quality depends on accurate text. Please fill dataset/transcripts.csv before training.")
        return

    if provider == "manual":
        validate_manual_csv(output_csv, selected_files)
        return

    if provider == "existing_subtitles":
        selected_names = {path.name for path in selected_files}
        manifest = [entry for entry in load_manifest(manifest_path) if str(entry.get("segment_file")) in selected_names]
        search_dirs = [
            project_path(path_value)
            for path_value in config.get("transcribe", {}).get("subtitle_search_dirs", ["../videos"])
        ]
        mappings = match_sources_by_duration(raw_audio_dir, search_dirs)
        rows, report = build_rows_from_subtitles(manifest, mappings)
        existing = load_existing_rows(output_csv) if output_csv.exists() and not args.force else {}
        merged_rows = []
        for filename, text in rows:
            final_text = text or existing.get(filename, "")
            merged_rows.append((filename, final_text))
        write_csv(output_csv, merged_rows)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"OK: matched subtitles and wrote transcripts -> {display_path(output_csv)}")
        print(f"OK: wrote subtitle match report -> {display_path(report_path)}")
        if report["segments_without_text"]:
            print(
                f"WARNING: {report['segments_without_text']} segment(s) still have blank text. "
                "Please review dataset/transcripts.csv."
            )
        return

    if provider == "whisper":
        raise SystemExit(
            "Whisper transcription is reserved but not wired yet.\n"
            "NEXT STEP: install the chosen Whisper dependency and extend scripts/transcribe_segments.py."
        )

    if provider == "funasr":
        raise SystemExit(
            "FunASR transcription is reserved but not wired yet.\n"
            "NEXT STEP: install FunASR locally and extend scripts/transcribe_segments.py."
        )


if __name__ == "__main__":
    main()
