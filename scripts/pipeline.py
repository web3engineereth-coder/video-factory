#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from common import ROOT, project_path


DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the manual-script-first video production workflow.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--stage", choices=["prepare", "publish", "review", "export", "all"], default="prepare")
    return parser.parse_args()


def load_config(path: Path) -> dict[str, Any]:
    config_path = project_path(path)
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def output_path(config: dict[str, Any], key: str, fallback: str) -> Path:
    return project_path(config.get("outputs", {}).get(key, fallback))


def run_step(label: str, script: str, config_path: Path) -> None:
    script_path = ROOT / script
    if not script_path.exists():
        raise SystemExit(f"Required script not found: {script_path}")
    print(f"\n==> {label}")
    subprocess.run([sys.executable, script, "--config", str(config_path)], cwd=ROOT, check=True)


def alignment_status(config: dict[str, Any]) -> str:
    episode = str(config.get("episode", "01")).zfill(2)
    report = output_path(config, "alignment_report", f"work/episode{episode}/alignment_report.md")
    if not report.exists():
        return "MISSING"
    for line in report.read_text(encoding="utf-8").splitlines():
        if line.startswith("- Conclusion:"):
            return line.split(":", 1)[1].strip()
    return "UNKNOWN"


def require_alignment_pass(config: dict[str, Any]) -> None:
    workflow = config.get("workflow", {})
    if not isinstance(workflow, dict) or not workflow.get("require_alignment_review", True):
        return
    status = alignment_status(config)
    if status != "PASS":
        episode = str(config.get("episode", "01")).zfill(2)
        report = output_path(config, "alignment_report", f"work/episode{episode}/alignment_report.md")
        raise SystemExit(
            "Alignment is not PASS; publish stopped.\n"
            f"Status: {status}\n"
            f"Please review: {report}\n"
            f"If needed, edit: {ROOT / 'work' / f'episode{episode}' / 'alignment_manual_fix.json'}"
        )


def prepare(config_path: Path, config: dict[str, Any]) -> None:
    run_step("1. parse_script.py", "scripts/parse_script.py", config_path)
    run_step("2. transcribe.py", "scripts/transcribe.py", config_path)
    run_step("3. align_script.py", "scripts/align_script.py", config_path)
    status = alignment_status(config)
    print("\nPrepare complete.")
    print(f"Alignment status: {status}")
    if status == "PASS":
        print("可以运行 publish。")
    else:
        episode = str(config.get("episode", "01")).zfill(2)
        print(f"请先检查: {output_path(config, 'alignment_report', f'work/episode{episode}/alignment_report.md')}")


def publish(config_path: Path, config: dict[str, Any]) -> None:
    run_step("1. align_script.py", "scripts/align_script.py", config_path)
    require_alignment_pass(config)
    run_step("2. make_video.py", "scripts/make_video.py", config_path)
    run_step("3. burn_subtitles.py", "scripts/burn_subtitles.py", config_path)
    run_step("4. generate_cover.py", "scripts/generate_cover.py", config_path)
    run_step("5. generate_endcard.py", "scripts/generate_endcard.py", config_path)
    run_step("6. assemble_video.py", "scripts/assemble_video.py", config_path)
    run_step("7. check_outputs.py", "scripts/check_outputs.py", config_path)
    run_step("8. generate_review_pack.py", "scripts/generate_review_pack.py", config_path)
    run_step("9. export_publish_package.py", "scripts/export_publish_package.py", config_path)
    episode = str(config.get("episode", "01")).zfill(2)
    print("\nPublish complete.")
    print(f"Final video: {output_path(config, 'publish', f'output/final_publish{episode}.mp4')}")
    print(f"Cover: {output_path(config, 'cover', f'output/cover{episode}.png')}")
    print(f"Review pack: {output_path(config, 'review_dir', f'work/episode{episode}/review')}")
    print(f"Publish package: {output_path(config, 'publish_package', f'output/publish_package/episode{episode}')}")


def review(config_path: Path) -> None:
    run_step("1. generate_review_pack.py", "scripts/generate_review_pack.py", config_path)


def export(config_path: Path) -> None:
    run_step("1. export_publish_package.py", "scripts/export_publish_package.py", config_path)


def main() -> None:
    args = parse_args()
    config_path = project_path(args.config)
    config = load_config(config_path)
    if args.stage == "prepare":
        prepare(config_path, config)
    elif args.stage == "publish":
        publish(config_path, config)
    elif args.stage == "review":
        review(config_path)
    elif args.stage == "export":
        export(config_path)
    else:
        prepare(config_path, config)
        require_alignment_pass(config)
        publish(config_path, config)


if __name__ == "__main__":
    main()
