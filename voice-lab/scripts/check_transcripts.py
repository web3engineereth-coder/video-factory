#!/usr/bin/env python3
"""Read-only checks for voice-lab dataset and list files."""

from __future__ import annotations

import csv
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET = PROJECT_ROOT / "dataset"
WAVS = DATASET / "wavs"
CSV_PATH = DATASET / "transcripts.csv"


def count_nonempty_lines(path: Path) -> int:
    if not path.exists():
        return 0
    return len([line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()])


def main() -> None:
    errors: list[str] = []
    warnings: list[str] = []

    print("=== voice-lab dataset check (read-only) ===\n")

    wav_files = sorted(WAVS.glob("*.wav")) if WAVS.exists() else []
    print(f"1. dataset/wavs/: {len(wav_files)} wav file(s)")
    if not wav_files:
        errors.append("No wav files in dataset/wavs/")

    if not CSV_PATH.exists():
        errors.append("dataset/transcripts.csv missing")
        print("2. transcripts.csv: MISSING")
    else:
        with CSV_PATH.open(encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != ["filename", "text"]:
                errors.append(f"Invalid CSV header: {reader.fieldnames}")
            rows = list(reader)
        print(f"2. transcripts.csv: {len(rows)} row(s), columns={reader.fieldnames}")

        csv_names = {r["filename"].strip() for r in rows}
        wav_names = {p.name for p in wav_files}
        empty_text = [r["filename"] for r in rows if not (r.get("text") or "").strip()]
        missing_wav = sorted(csv_names - wav_names)
        missing_csv = sorted(wav_names - csv_names)

        print(f"3. filename match: csv={len(csv_names)}, wavs={len(wav_names)}")
        if missing_wav:
            errors.append("CSV entries without wav")
            print("   CSV has but wavs/ missing:")
            for name in missing_wav:
                print(f"     - {name}")
        if missing_csv:
            warnings.append("Wavs without CSV row")
            print("   wavs/ has but CSV missing:")
            for name in missing_csv:
                print(f"     - {name}")
        if not missing_wav and not missing_csv and csv_names:
            print("   OK: all filenames match")

        print(f"4. empty text rows: {len(empty_text)}")
        if empty_text:
            errors.append("Rows with empty text")
            for name in empty_text:
                print(f"     - {name}")

    for label, path in [
        ("5. metadata.list", DATASET / "metadata.list"),
        ("6. train.list", DATASET / "train.list"),
        ("7. val.list", DATASET / "val.list"),
    ]:
        n = count_nonempty_lines(path)
        status = "OK" if n > 0 else "MISSING/EMPTY"
        print(f"{label}: {status} ({n} lines)")
        if n == 0:
            errors.append(f"{path.name} missing or empty")

    report_path = DATASET / "build_report.json"
    print(f"8. build_report.json: {'OK' if report_path.exists() else 'MISSING'}")
    if report_path.exists():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        usable = report.get("usable_wavs", "?")
        duration = report.get("total_duration_seconds", "?")
        print(f"   usable_wavs={usable}, total_duration_seconds={duration} ({float(duration)/60:.1f} min)")

    print()
    if warnings:
        print("WARNINGS:")
        for w in warnings:
            print(f"  - {w}")
    if errors:
        print("ERRORS:")
        for e in errors:
            print(f"  - {e}")
        raise SystemExit(1)
    print("RESULT: dataset checks passed.")


if __name__ == "__main__":
    main()
