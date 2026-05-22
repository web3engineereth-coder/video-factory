from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from modules.pipeline.asset_registry import load_episode_assets
from modules.pipeline.path_resolver import ensure_dir, get_project_root
from modules.pipeline.run_manager import create_run
from modules.pipeline.workflow_state import read_json, write_json

from .subtitle_checker import check_no_forbidden_files, check_required_assets
from .subtitle_config import load_subtitle_config


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate standardized subtitle run outputs.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="Run one subtitle task.")
    run_parser.add_argument("--project", required=True)
    run_parser.add_argument("--episode", required=True)
    return parser.parse_args(argv)


def append_log(log_path: Path, message: str) -> None:
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")


def _selected_asset_path(assets_payload: dict[str, Any], key: str) -> str:
    selected = assets_payload.get("selected_assets", [])
    if not isinstance(selected, list):
        return ""
    for item in selected:
        if isinstance(item, dict) and str(item.get("key", "")) == key:
            return str(item.get("path", ""))
    return ""


def build_subtitle_report(
    path: Path,
    *,
    run_id: str,
    project: str,
    episode: str,
    success: bool,
    failure_reason: str | None,
    asset_checks: dict[str, Any],
    outputs: dict[str, Any],
) -> None:
    lines = [
        "# Subtitle Report",
        "",
        f"- run_id: `{run_id}`",
        f"- project: `{project}`",
        f"- episode: `{episode}`",
        "",
        "## Required Asset Checks",
        "",
    ]
    for check in asset_checks.get("checks", []):
        icon = "✅" if check["status"] == "pass" else "❌"
        lines.append(f"- {icon} `{check['asset_key']}`: {check['detail']}")
    lines += ["", "## Result", ""]
    lines.append(f"- success: `{'yes' if success else 'no'}`")
    if failure_reason:
        lines.append(f"- failure_reason: {failure_reason}")
        lines.append("- next_action: Run TTS workflow first to generate voiceover_audio, then re-run subtitle workflow.")
    else:
        lines.append("- next_action: Promote subtitle outputs to episode assets.yaml.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_subtitle(args: argparse.Namespace) -> int:
    config = load_subtitle_config()
    context = create_run(args.project, args.episode, "subtitle_narration", "subtitle")
    run_dir = context.run_dir
    artifacts_dir = ensure_dir(run_dir / "artifacts" / "subtitles")
    reports_dir = ensure_dir(run_dir / "reports")
    log_path = run_dir / "log.txt"
    report_path = reports_dir / "subtitle_report.md"

    assets_payload = load_episode_assets(args.project, args.episode)
    voiceover_audio_path = _selected_asset_path(assets_payload, "voiceover_audio")
    voiceover_script_path = _selected_asset_path(assets_payload, "voiceover_script")

    inputs_payload = {
        "project": args.project,
        "episode": args.episode,
        "voiceover_audio": voiceover_audio_path,
        "voiceover_script": voiceover_script_path,
    }
    write_json(run_dir / "inputs.json", inputs_payload)
    manifest = read_json(run_dir / "manifest.json", {})
    manifest["inputs"] = inputs_payload
    manifest["status"] = "running"
    write_json(run_dir / "manifest.json", manifest)

    asset_checks, asset_code = check_required_assets(args.project, args.episode)
    append_log(log_path, f"asset_check: success={asset_code == 0} reason={asset_checks.get('failure_reason', '')}")

    subtitles_srt = artifacts_dir / "subtitles.srt"
    subtitles_ass = artifacts_dir / "subtitles.ass"
    subtitle_manifest_path = artifacts_dir / "subtitle_manifest.json"
    subtitle_check_path = artifacts_dir / "subtitle_check_report.md"

    outputs: dict[str, Any] = {
        "subtitles_srt": str(subtitles_srt),
        "subtitles_ass": str(subtitles_ass),
        "subtitle_manifest": str(subtitle_manifest_path),
        "subtitle_check_report": str(subtitle_check_path),
    }

    success = False
    failure_reason: str | None = None

    if asset_code != 0:
        failure_reason = asset_checks.get("failure_reason", "required assets missing")
        append_log(log_path, f"subtitle blocked: {failure_reason}")
    else:
        # Check for forbidden keywords in input paths
        input_paths = [p for p in [voiceover_audio_path, voiceover_script_path] if p]
        violations = check_no_forbidden_files(input_paths, config.forbidden_keywords)
        if violations:
            failure_reason = "forbidden keyword in input: " + "; ".join(violations)
            append_log(log_path, f"subtitle blocked: {failure_reason}")
        else:
            # Placeholder: actual subtitle generation not yet implemented
            # When voiceover_audio is available, this section will call the alignment engine
            failure_reason = "subtitle generation engine not yet implemented"
            append_log(log_path, "subtitle generation: engine not yet implemented, blocked at synthesis step")

    write_json(run_dir / "outputs.json", outputs)
    build_subtitle_report(
        report_path,
        run_id=context.run_id,
        project=args.project,
        episode=args.episode,
        success=success,
        failure_reason=failure_reason,
        asset_checks=asset_checks,
        outputs=outputs,
    )
    manifest = read_json(run_dir / "manifest.json", {})
    manifest["status"] = "success" if success else "failed"
    manifest["outputs"] = outputs
    manifest["reports"] = [str(report_path)]
    manifest["artifacts"] = []
    manifest["failure_reason"] = failure_reason
    write_json(run_dir / "manifest.json", manifest)

    print(json.dumps({
        "subtitle_run_id": context.run_id,
        "run_dir": str(run_dir),
        "status": manifest["status"],
        "failure_reason": failure_reason,
    }, ensure_ascii=False, indent=2))
    return 0 if success else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "run":
        raise SystemExit(f"Unsupported command: {args.command}")
    return run_subtitle(args)


if __name__ == "__main__":
    raise SystemExit(main())
