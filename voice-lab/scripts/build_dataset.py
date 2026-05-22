#!/usr/bin/env python
from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

from utils_audio import display_path, load_audio, load_config, project_path, save_audio


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a GPT-SoVITS-ready dataset from selected audio segments.")
    parser.add_argument("--force", action="store_true", help="Rebuild dataset wavs and list files.")
    return parser.parse_args()


def load_transcripts(path: Path) -> dict[str, str]:
    if not path.exists():
        raise SystemExit(
            f"Transcript file not found: {display_path(path)}\n"
            "NEXT STEP: run `python scripts/transcribe_segments.py` first."
        )
    with path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != ["filename", "text"]:
            raise SystemExit(
                f"Invalid CSV header in {display_path(path)}. Expected exactly: filename,text"
            )
        return {str(row.get("filename", "")).strip(): str(row.get("text", "")).strip() for row in reader}


def format_metadata_record(wav_path: Path, speaker_name: str, language: str, text: str) -> str:
    return f"{wav_path.as_posix()}|{speaker_name}|{language}|{text}"


def main() -> None:
    args = parse_args()
    config = load_config()
    selected_dir = project_path(config.get("paths", {}).get("selected_dir", "samples/selected"))
    dataset_dir = project_path(config.get("paths", {}).get("dataset_dir", "dataset"))
    wavs_dir = dataset_dir / "wavs"
    transcripts_csv = project_path(config.get("paths", {}).get("transcripts_csv", "dataset/transcripts.csv"))
    speaker_name = str(config.get("dataset", {}).get("speaker_name", "speaker"))
    language = str(config.get("dataset", {}).get("language", "zh"))
    train_ratio = float(config.get("dataset", {}).get("train_ratio", 0.9))

    selected_dir.mkdir(parents=True, exist_ok=True)
    wavs_dir.mkdir(parents=True, exist_ok=True)

    selected_files = sorted(path for path in selected_dir.glob("*.wav"))
    if not selected_files:
        print(f"WARNING: no selected wav files found in {display_path(selected_dir)}")
        return

    transcripts = load_transcripts(transcripts_csv)
    metadata_lines: list[str] = []
    dataset_items: list[str] = []
    skipped_missing_text: list[str] = []
    total_duration = 0.0

    for segment_path in selected_files:
        text = transcripts.get(segment_path.name, "").strip()
        if not text or text.upper() == "TODO":
            skipped_missing_text.append(segment_path.name)
            continue

        target_path = wavs_dir / segment_path.name
        if args.force or not target_path.exists():
            audio, sample_rate = load_audio(segment_path)
            save_audio(target_path, audio, sample_rate)
        else:
            _, sample_rate = load_audio(target_path)

        audio, sample_rate = load_audio(target_path)
        total_duration += len(audio) / float(sample_rate) if sample_rate else 0.0
        metadata_lines.append(format_metadata_record(target_path, speaker_name, language, text))
        dataset_items.append(target_path.as_posix())

    if not metadata_lines:
        raise SystemExit(
            "No dataset items were built because no selected wav files have accurate transcript text.\n"
            "NEXT STEP: fill dataset/transcripts.csv, then rerun build_dataset.py."
        )

    random.seed(42)
    shuffled = list(dataset_items)
    random.shuffle(shuffled)
    split_index = max(1, int(len(shuffled) * train_ratio)) if len(shuffled) > 1 else len(shuffled)
    if split_index >= len(shuffled) and len(shuffled) > 1:
        split_index = len(shuffled) - 1
    train_items = shuffled[:split_index] or shuffled[:1]
    val_items = shuffled[split_index:] or shuffled[-1:]

    (dataset_dir / "metadata.list").write_text("\n".join(metadata_lines) + "\n", encoding="utf-8")
    (dataset_dir / "train.list").write_text("\n".join(train_items) + "\n", encoding="utf-8")
    (dataset_dir / "val.list").write_text("\n".join(val_items) + "\n", encoding="utf-8")

    readme_lines = [
        "# Dataset Status",
        "",
        f"- speaker_name: `{speaker_name}`",
        f"- language: `{language}`",
        f"- usable_wavs: `{len(dataset_items)}`",
        f"- skipped_missing_text: `{len(skipped_missing_text)}`",
        "",
        "## Note",
        "",
        "GPT-SoVITS training quality depends on accurate text for each wav.",
        "This directory is built only from selected segments that already have non-empty transcript text.",
    ]
    (dataset_dir / "README.md").write_text("\n".join(readme_lines) + "\n", encoding="utf-8")

    report = {
        "total_selected_wavs": len(selected_files),
        "usable_wavs": len(dataset_items),
        "skipped_missing_text": len(skipped_missing_text),
        "skipped_files": skipped_missing_text,
        "train_items": len(train_items),
        "val_items": len(val_items),
        "total_duration_seconds": round(total_duration, 3),
    }
    report_path = dataset_dir / "build_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK: built dataset with {len(dataset_items)} wav(s) -> {display_path(dataset_dir)}")
    if skipped_missing_text:
        print(
            f"WARNING: skipped {len(skipped_missing_text)} wav(s) without transcript text. "
            f"See {display_path(report_path)}"
        )


if __name__ == "__main__":
    main()
