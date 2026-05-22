#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
from pathlib import Path

from utils_audio import (
    display_path,
    fixed_chunks,
    load_audio,
    load_config,
    normalize_peak,
    project_path,
    save_audio,
    split_on_silence,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Split raw audio into 5-15 second voice segments.")
    parser.add_argument("--force", action="store_true", help="Rebuild segment files even if they already exist.")
    return parser.parse_args()


def refine_segments(
    segments: list[tuple[int, int]],
    sample_rate: int,
    min_seconds: float,
    max_seconds: float,
) -> list[tuple[int, int]]:
    refined: list[tuple[int, int]] = []
    max_frames = int(max_seconds * sample_rate)
    min_frames = int(min_seconds * sample_rate)
    for start, end in segments:
        length = end - start
        if length < min_frames:
            continue
        if length <= max_frames:
            refined.append((start, end))
            continue
        cursor = start
        step = int(min(max_seconds, 10) * sample_rate)
        while cursor < end:
            chunk_end = min(end, cursor + step)
            if chunk_end - cursor >= min_frames:
                refined.append((cursor, chunk_end))
            cursor = chunk_end
    return refined


def main() -> None:
    args = parse_args()
    config = load_config()
    raw_dir = project_path(config.get("paths", {}).get("raw_audio_dir", "samples/raw_audio"))
    segments_dir = project_path(config.get("paths", {}).get("segments_dir", "samples/segments"))
    manifest_path = segments_dir / "manifest.json"
    min_seconds = float(config.get("audio", {}).get("min_segment_seconds", 5))
    max_seconds = float(config.get("audio", {}).get("max_segment_seconds", 15))
    silence_threshold_db = float(config.get("audio", {}).get("silence_threshold_db", -40))

    raw_dir.mkdir(parents=True, exist_ok=True)
    segments_dir.mkdir(parents=True, exist_ok=True)
    audio_files = sorted(path for path in raw_dir.glob("*.wav"))
    if not audio_files:
        print(f"WARNING: no raw audio found in {display_path(raw_dir)}")
        return

    manifest: list[dict[str, object]] = []
    for audio_path in audio_files:
        audio, sample_rate = load_audio(audio_path)
        segments = split_on_silence(audio, sample_rate, silence_threshold_db=silence_threshold_db, min_silence_seconds=0.45)
        segments = refine_segments(segments, sample_rate, min_seconds, max_seconds)
        if not segments:
            segments = refine_segments(fixed_chunks(audio, sample_rate, chunk_seconds=10.0), sample_rate, min_seconds, max_seconds)

        for index, (start, end) in enumerate(segments, start=1):
            output_path = segments_dir / f"{audio_path.stem}_seg_{index:04d}.wav"
            if output_path.exists() and not args.force:
                pass
            else:
                chunk = normalize_peak(audio[start:end])
                save_audio(output_path, chunk, sample_rate)
            manifest.append(
                {
                    "segment_file": output_path.name,
                    "source_audio": audio_path.name,
                    "source_stem": audio_path.stem,
                    "start_seconds": round(start / float(sample_rate), 3),
                    "end_seconds": round(end / float(sample_rate), 3),
                    "duration_seconds": round((end - start) / float(sample_rate), 3),
                }
            )
        print(f"OK: split {display_path(audio_path)} into {len(segments)} segment(s)")

    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK: wrote segment manifest -> {display_path(manifest_path)}")


if __name__ == "__main__":
    main()
