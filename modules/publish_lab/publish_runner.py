from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any

from modules.pipeline.asset_registry import load_episode_assets
from modules.pipeline.path_resolver import ensure_dir, get_project_root
from modules.pipeline.run_manager import create_run
from modules.pipeline.workflow_state import read_json, write_json

from .publish_checker import check_no_forbidden_files, check_required_assets
from .publish_config import load_publish_config

_MODE_REQUIRED_ASSETS: dict[str, list[str]] = {
    "export_preview": ["yolo_compare_video"],
    "export_final": ["final_draft_video", "publish_note"],
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run publish/export workflow.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="Run one publish step.")
    run_parser.add_argument("--project", required=True)
    run_parser.add_argument("--episode", required=True)
    run_parser.add_argument("--mode", required=True, choices=list(_MODE_REQUIRED_ASSETS.keys()))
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


def _resolve_preview_source(assets_payload: dict[str, Any]) -> tuple[str, str]:
    """Return (source_path, source_asset_key). Prefers edit_preview over yolo_compare_video."""
    edit_preview = _selected_asset_path(assets_payload, "edit_preview")
    if edit_preview and Path(edit_preview).exists():
        return edit_preview, "edit_preview"
    yolo = _selected_asset_path(assets_payload, "yolo_compare_video")
    return yolo, "yolo_compare_video"


def build_publish_report(
    path: Path,
    *,
    run_id: str,
    project: str,
    episode: str,
    mode: str,
    status: str,
    failure_reason: str | None,
    asset_checks: dict[str, Any],
    export_target: str,
    exported: bool,
    source_asset: str,
) -> None:
    is_real = exported
    title = "Publish Export Report" if is_real else "Publish Export Report (Blocked)"
    lines = [
        f"# {title}",
        "",
        f"- run_id: `{run_id}`",
        f"- project: `{project}`",
        f"- episode: `{episode}`",
        f"- mode: `{mode}`",
        f"- source_asset: `{source_asset}`",
        "",
    ]
    if is_real:
        lines += [
            "> **这是真实 export_preview 导出。**",
            "> 文件已复制到 storage/exports。不包含 TTS 和字幕，仅供预览用途。",
        ]
    else:
        lines += [
            "> **资产检查未通过，未执行真实 export。**",
        ]
    lines += [
        "",
        "## Required Asset Checks",
        "",
    ]
    for check in asset_checks.get("checks", []):
        icon = "✅" if check["status"] == "pass" else "❌"
        lines.append(f"- {icon} `{check['asset_key']}`: {check['detail']}")
    lines += [
        "",
        "## Export Target",
        "",
        f"- target_path: `{export_target}`",
        f"- exported: `{str(exported).lower()}`",
        "",
        "## Result",
        "",
        f"- status: `{status}`",
    ]
    if failure_reason:
        lines.append(f"- failure_reason: {failure_reason}")
        lines.append("- next_action: Resolve missing assets before running publish workflow.")
    else:
        lines.append(f"- output: `{export_target}`")
        lines.append("- not_final_reason: no TTS / no subtitles / preview only")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_publish(args: argparse.Namespace) -> int:
    config = load_publish_config()
    if args.mode not in config.modes:
        raise SystemExit(f"Unsupported mode: {args.mode}. Supported: {config.modes}")

    required = _MODE_REQUIRED_ASSETS[args.mode]
    task_name = f"publish_{args.mode}"
    context = create_run(args.project, args.episode, "publish_narration", task_name)
    run_dir = context.run_dir
    reports_dir = ensure_dir(run_dir / "reports")
    log_path = run_dir / "log.txt"
    report_path = reports_dir / "publish_report.md"
    run_manifest_path = reports_dir / "export_manifest.json"

    assets_payload = load_episode_assets(args.project, args.episode)
    input_paths = [_selected_asset_path(assets_payload, k) for k in required if _selected_asset_path(assets_payload, k)]

    inputs_payload: dict[str, Any] = {
        "project": args.project,
        "episode": args.episode,
        "mode": args.mode,
        "required_assets": required,
    }
    for k in required:
        inputs_payload[k] = _selected_asset_path(assets_payload, k)

    write_json(run_dir / "inputs.json", inputs_payload)
    manifest = read_json(run_dir / "manifest.json", {})
    manifest["inputs"] = inputs_payload
    manifest["status"] = "running"
    write_json(run_dir / "manifest.json", manifest)

    asset_checks, asset_code = check_required_assets(args.project, args.episode, required)
    append_log(log_path, f"asset_check mode={args.mode}: success={asset_code == 0} reason={asset_checks.get('failure_reason', '')}")

    export_path_template = config.export_path_preview if args.mode == "export_preview" else config.export_path_final
    export_target = export_path_template.format(project=args.project, episode=args.episode)
    export_abs = get_project_root() / export_target

    status = "failed"
    failure_reason: str | None = None
    exported = False
    source_asset = "yolo_compare_video"

    outputs: dict[str, Any] = {
        "publish_report": str(report_path),
        "export_manifest": str(run_manifest_path),
    }

    if asset_code != 0:
        failure_reason = asset_checks.get("failure_reason", "required assets missing")
        append_log(log_path, f"publish blocked: {failure_reason}")
    else:
        violations = check_no_forbidden_files(input_paths, config.forbidden_keywords)
        if violations:
            failure_reason = "forbidden keyword in input: " + "; ".join(violations)
            append_log(log_path, f"publish blocked: {failure_reason}")
        elif args.mode == "export_preview":
            src_path_str, source_asset = _resolve_preview_source(assets_payload)
            src_path = Path(src_path_str)
            if not src_path.exists():
                failure_reason = f"source file not found: {src_path}"
                append_log(log_path, f"publish blocked: {failure_reason}")
            else:
                try:
                    ensure_dir(export_abs.parent)
                    shutil.copy2(str(src_path), str(export_abs))
                    exported = True
                    status = "success"
                    append_log(log_path, f"export success: {src_path} → {export_abs}")
                    outputs["final_compare_preview_mp4"] = str(export_abs)

                    # Write export_preview_manifest.json beside the exported file
                    export_dir_manifest = export_abs.parent / "export_preview_manifest.json"
                    write_json(export_dir_manifest, {
                        "run_id": context.run_id,
                        "project": args.project,
                        "episode": args.episode,
                        "mode": args.mode,
                        "source_asset": source_asset,
                        "source_path": str(src_path),
                        "output": str(export_abs),
                        "exported": True,
                        "not_final_reason": "no TTS / no subtitles / preview only",
                    })
                    outputs["export_preview_manifest"] = str(export_dir_manifest)
                    append_log(log_path, f"manifest written: {export_dir_manifest}")
                except Exception as exc:
                    failure_reason = str(exc)
                    append_log(log_path, f"export failed: {exc}")
        else:
            # export_final: render engine not yet implemented
            status = "ready_to_export"
            append_log(log_path, f"contract check passed for {args.mode}, export engine not yet implemented")

    write_json(run_dir / "outputs.json", outputs)

    build_publish_report(
        report_path,
        run_id=context.run_id,
        project=args.project,
        episode=args.episode,
        mode=args.mode,
        status=status,
        failure_reason=failure_reason,
        asset_checks=asset_checks,
        export_target=export_target,
        exported=exported,
        source_asset=source_asset,
    )

    export_manifest_content: dict[str, Any] = {
        "run_id": context.run_id,
        "project": args.project,
        "episode": args.episode,
        "mode": args.mode,
        "status": status,
        "export_target": export_target,
        "exported": exported,
        "failure_reason": failure_reason,
    }
    write_json(run_manifest_path, export_manifest_content)

    manifest = read_json(run_dir / "manifest.json", {})
    manifest["status"] = status
    manifest["outputs"] = outputs
    manifest["reports"] = [str(report_path)]
    manifest["artifacts"] = [str(export_abs)] if exported else []
    manifest["failure_reason"] = failure_reason
    write_json(run_dir / "manifest.json", manifest)

    print(json.dumps({
        "publish_run_id": context.run_id,
        "run_dir": str(run_dir),
        "status": status,
        "mode": args.mode,
        "exported": exported,
        "export_path": str(export_abs) if exported else None,
        "source_asset": source_asset,
        "failure_reason": failure_reason,
    }, ensure_ascii=False, indent=2))
    return 0 if status in ("success", "ready_to_export") else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "run":
        raise SystemExit(f"Unsupported command: {args.command}")
    return run_publish(args)


if __name__ == "__main__":
    raise SystemExit(main())
