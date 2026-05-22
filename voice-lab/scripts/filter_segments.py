#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path

import numpy as np

from utils_audio import audio_stats, display_path, load_audio, load_config, normalize_peak, project_path, save_audio


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Filter usable voice segments for training.")
    parser.add_argument("--force", action="store_true", help="Rebuild selected segments even if they already exist.")
    return parser.parse_args()


def reject_reason(stats, min_seconds: float, max_seconds: float) -> str | None:
    if stats.duration_seconds < min_seconds:
        return "too_short"
    if stats.duration_seconds > max_seconds:
        return "too_long"
    if stats.rms_db < -32:
        return "too_quiet"
    if stats.silence_ratio > 0.45:
        return "too_silent"
    if stats.clipped_ratio > 0.02:
        return "clipped"
    if stats.peak < 0.02:
        return "near_silence"
    return None


def main() -> None:
    args = parse_args()
    config = load_config()
    segments_dir = project_path(config.get("paths", {}).get("segments_dir", "samples/segments"))
    selected_dir = project_path(config.get("paths", {}).get("selected_dir", "samples/selected"))
    clean_dir = project_path(config.get("paths", {}).get("clean_audio_dir", "samples/clean_audio"))
    min_seconds = float(config.get("dataset", {}).get("min_duration", 5))
    max_seconds = float(config.get("dataset", {}).get("max_duration", 15))
    silence_threshold_db = float(config.get("audio", {}).get("silence_threshold_db", -40))

    segments_dir.mkdir(parents=True, exist_ok=True)
    selected_dir.mkdir(parents=True, exist_ok=True)
    clean_dir.mkdir(parents=True, exist_ok=True)

    segment_files = sorted(path for path in segments_dir.glob("*.wav"))
    if not segment_files:
        print(f"WARNING: no segments found in {display_path(segments_dir)}")
        return

    report_counter: Counter[str] = Counter()
    total_duration = 0.0
    selected_duration = 0.0
    selected_count = 0

    for segment_path in segment_files:
        audio, sample_rate = load_audio(segment_path)
        stats = audio_stats(audio, sample_rate, silence_threshold_db=silence_threshold_db)
        total_duration += stats.duration_seconds
        reason = reject_reason(stats, min_seconds, max_seconds)
        if reason is not None:
            report_counter[reason] += 1
            continue

        normalized = normalize_peak(audio)
        selected_path = selected_dir / segment_path.name
        clean_path = clean_dir / segment_path.name
        if args.force or not selected_path.exists():
            save_audio(selected_path, normalized, sample_rate)
        if args.force or not clean_path.exists():
            save_audio(clean_path, normalized, sample_rate)
        report_counter["selected"] += 1
        selected_count += 1
        selected_duration += stats.duration_seconds

    report = {
        "total_segments": len(segment_files),
        "selected_segments": selected_count,
        "discarded_segments": len(segment_files) - selected_count,
        "discard_reasons": {key: value for key, value in report_counter.items() if key != "selected"},
        "accepted_duration_seconds": round(selected_duration, 3),
        "total_duration_seconds": round(total_duration, 3),
    }
    report_path = project_path("samples/filter_report.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK: kept {selected_count}/{len(segment_files)} segments -> {display_path(report_path)}")


if __name__ == "__main__":
    main()
