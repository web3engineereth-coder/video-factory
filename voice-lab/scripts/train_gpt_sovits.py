#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
from pathlib import Path

from utils_audio import display_path, load_config, project_path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare GPT-SoVITS training or fine-tuning commands.")
    return parser.parse_args()


def dataset_has_real_text(metadata_path: Path) -> bool:
    if not metadata_path.exists():
        return False
    for line in metadata_path.read_text(encoding="utf-8").splitlines():
        parts = line.split("|")
        if len(parts) >= 4 and parts[3].strip() and parts[3].strip() != "TODO":
            return True
    return False


def count_lines(path: Path) -> int:
    if not path.exists():
        return 0
    return len([line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()])


def write_train_commands(path: Path, config: dict, dataset_dir: Path, metadata_path: Path) -> None:
    project_dir = project_path(config.get("gpt_sovits", {}).get("project_dir", "../GPT-SoVITS"))
    output_model_dir = project_path(config.get("gpt_sovits", {}).get("output_model_dir", "models/gpt_sovits_my_voice"))
    lines = [
        "# GPT-SoVITS Training Commands",
        "",
        "This project does not hardcode GPT-SoVITS internal training commands because the upstream workflow changes across versions.",
        "Use this checklist inside your local GPT-SoVITS project after confirming the current official README.",
        "",
        f"- GPT-SoVITS project: `{project_dir}`",
        f"- Dataset wavs: `{dataset_dir / 'wavs'}`",
        f"- Metadata list: `{metadata_path}`",
        f"- Output model dir: `{output_model_dir}`",
        "",
        "## Recommended next steps",
        "",
        "1. Confirm every wav has accurate text, not TODO placeholders.",
        "2. Follow the current GPT-SoVITS README for dataset indexing / preprocessing.",
        "3. Point GPT-SoVITS to `dataset/metadata.list`, `dataset/train.list`, and `dataset/val.list`.",
        "4. Use the current GPT-SoVITS training script or web UI in your local checkout.",
        "5. Save the trained model under `models/gpt_sovits_my_voice/`.",
        "",
        "## Reminder",
        "",
        "- Do not upload your voice dataset to unknown cloud services.",
        "- Do not commit wav files, videos, or model weights into Git.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parse_args()
    config = load_config()
    gpt_dir = project_path(config.get("gpt_sovits", {}).get("project_dir", "../GPT-SoVITS"))
    dataset_dir = project_path(config.get("paths", {}).get("dataset_dir", "dataset"))
    wavs_dir = dataset_dir / "wavs"
    metadata_path = dataset_dir / "metadata.list"
    train_path = dataset_dir / "train.list"
    val_path = dataset_dir / "val.list"
    build_report_path = dataset_dir / "build_report.json"
    train_commands_path = PROJECT_ROOT / "train_commands.md"

    if not gpt_dir.exists():
        write_train_commands(train_commands_path, config, dataset_dir, metadata_path)
        raise SystemExit(f"GPT-SoVITS project not found: {gpt_dir}\nSee {display_path(train_commands_path)}")
    if not wavs_dir.exists():
        write_train_commands(train_commands_path, config, dataset_dir, metadata_path)
        raise SystemExit(f"Dataset wavs not found: {wavs_dir}\nSee {display_path(train_commands_path)}")
    if not metadata_path.exists() or not train_path.exists() or not val_path.exists():
        write_train_commands(train_commands_path, config, dataset_dir, metadata_path)
        raise SystemExit(f"Dataset lists are incomplete. See {display_path(train_commands_path)}")
    if not dataset_has_real_text(metadata_path):
        write_train_commands(train_commands_path, config, dataset_dir, metadata_path)
        raise SystemExit(
            "Current dataset lacks usable transcript text. Please add accurate transcripts in dataset/transcripts.csv before training.\n"
            f"See {display_path(train_commands_path)}"
        )

    metadata_count = count_lines(metadata_path)
    train_count = count_lines(train_path)
    val_count = count_lines(val_path)
    if metadata_count < 3:
        write_train_commands(train_commands_path, config, dataset_dir, metadata_path)
        raise SystemExit(
            "Dataset is too small for a meaningful GPT-SoVITS fine-tune right now.\n"
            "NEXT STEP: collect more clean voice segments and transcripts first."
        )

    write_train_commands(train_commands_path, config, dataset_dir, metadata_path)
    report_note = ""
    if build_report_path.exists():
        try:
            report = json.loads(build_report_path.read_text(encoding="utf-8"))
            duration = float(report.get("total_duration_seconds", 0.0))
            report_note = f"\nDataset summary: {metadata_count} wavs, {duration / 60.0:.1f} minutes of transcribed audio."
        except Exception:
            report_note = f"\nDataset summary: {metadata_count} wavs, train={train_count}, val={val_count}."
    print(
        "WARNING: training commands were prepared, but this script does not pretend training succeeded.\n"
        f"Next step: review {display_path(train_commands_path)} and run the matching GPT-SoVITS commands in {display_path(gpt_dir)}."
        f"{report_note}"
    )


if __name__ == "__main__":
    main()
