from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from modules.pipeline.asset_registry import load_episode_assets, save_episode_assets
from modules.pipeline.path_resolver import ensure_dir, get_project_root
from modules.pipeline.run_manager import create_run
from modules.pipeline.workflow_state import read_json, write_json

from .edit_checker import check_no_forbidden_files, check_required_assets
from .edit_config import load_edit_config

_MODE_REQUIRED_ASSETS: dict[str, list[str]] = {
    "preview_no_tts": ["yolo_compare_video"],
    "final_with_voice": ["yolo_compare_video", "voiceover_audio", "subtitle_ass"],
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run edit workflow.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="Run one edit step.")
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


def _get_video_dimensions(path: Path) -> tuple[int, int]:
    """Return (width, height) or (0, 0) on failure."""
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=width,height",
                "-of", "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        data = json.loads(result.stdout)
        streams = data.get("streams", [])
        if streams:
            return int(streams[0].get("width", 0)), int(streams[0].get("height", 0))
    except Exception:
        pass
    return 0, 0


def _render_preview_no_tts(
    src: Path,
    dst: Path,
    target_w: int,
    target_h: int,
    log_path: Path,
) -> None:
    """Copy or scale src → dst. Uses shutil.copy2 when dimensions already match."""
    w, h = _get_video_dimensions(src)
    if w == target_w and h == target_h:
        shutil.copy2(str(src), str(dst))
        append_log(log_path, f"render: direct copy {src} → {dst} ({w}x{h})")
    else:
        # Scale to fit target, letterbox/pillarbox with black bars, no crop
        vf = (
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
            f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color=black"
        )
        cmd = [
            "ffmpeg", "-y", "-i", str(src),
            "-vf", vf,
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-c:a", "copy",
            str(dst),
        ]
        append_log(log_path, f"render: ffmpeg scale {w}x{h} → {target_w}x{target_h}")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg failed: {result.stderr[-500:]}")
        append_log(log_path, "render: ffmpeg completed successfully")


def _promote_to_library(run_id: str, project: str, episode: str, src: Path) -> Path:
    """Copy artifact to stable library path and return the library path."""
    library_dir = ensure_dir(
        get_project_root()
        / "storage" / "library" / "generated" / "clips" / "edit"
        / project / episode / run_id
    )
    dst = library_dir / src.name
    shutil.copy2(str(src), str(dst))
    return dst


def _register_asset(
    project: str,
    episode: str,
    run_id: str,
    library_path: Path,
) -> None:
    """Append edit_preview to assets.yaml selected_assets."""
    payload = load_episode_assets(project, episode)
    selected = payload.get("selected_assets", [])
    if not isinstance(selected, list):
        selected = []

    # Remove existing edit_preview entry if present
    selected = [s for s in selected if not (isinstance(s, dict) and s.get("key") == "edit_preview")]

    selected.append({
        "key": "edit_preview",
        "type": "edit_preview",
        "path": str(library_path),
        "source_run_id": run_id,
        "description": "no_tts 预览版剪辑视频，用于临时导出",
        "status": "selected",
    })
    payload["selected_assets"] = selected
    save_episode_assets(project, episode, payload)


def _build_timeline_json(src_path: Path, run_id: str, mode: str) -> dict[str, Any]:
    w, h = _get_video_dimensions(src_path)
    return {
        "run_id": run_id,
        "mode": mode,
        "voice_mode": "none",
        "resolution": f"{w}x{h}",
        "clips": [
            {
                "index": 0,
                "source": str(src_path),
                "start": 0,
                "end": -1,
                "label": "yolo_compare_full",
            }
        ],
        "audio_tracks": [],
        "subtitle_tracks": [],
        "not_final_reason": "TTS and subtitle not ready",
    }


def build_edit_report(
    path: Path,
    *,
    run_id: str,
    project: str,
    episode: str,
    mode: str,
    status: str,
    failure_reason: str | None,
    asset_checks: dict[str, Any],
    config_summary: dict[str, Any],
    library_path: str | None = None,
) -> None:
    is_real_render = status == "success"
    title = "Edit Run Report" if is_real_render else "Edit Run Report (Blocked)"
    lines = [
        f"# {title}",
        "",
        f"- run_id: `{run_id}`",
        f"- project: `{project}`",
        f"- episode: `{episode}`",
        f"- mode: `{mode}`",
        f"- voice_mode: `none`",
        f"- render_engine: `copy_or_ffmpeg`",
        f"- publish_level: `preview`",
        "",
    ]
    if is_real_render:
        lines += [
            "> **这是真实渲染的 preview_no_tts 版本。**",
            "> 不包含 TTS 口播和字幕。仅供预览用途，不用于正式发布。",
        ]
    else:
        lines += [
            "> **这是 contract check / blocked run。**",
            "> 资产检查未通过，未生成真实视频文件。",
        ]
    lines += [
        "",
        "## Required Asset Checks",
        "",
    ]
    for check in asset_checks.get("checks", []):
        icon = "✅" if check["status"] == "pass" else "❌"
        lines.append(f"- {icon} `{check['asset_key']}`: {check['detail']}")
    lines += ["", "## Edit Config", ""]
    for k, v in config_summary.items():
        lines.append(f"- `{k}`: `{v}`")
    lines += ["", "## Result", ""]
    lines.append(f"- status: `{status}`")
    lines.append(f"- source_asset: `yolo_compare_video`")
    if failure_reason:
        lines.append(f"- failure_reason: {failure_reason}")
        lines.append("- next_action: Resolve missing assets before running edit workflow.")
    else:
        lines.append(f"- library_path: `{library_path}`")
        lines.append("- not_final_reason: TTS/subtitle/final edit not ready")
        lines.append("- next_action: Run publish_runner export_preview to export to storage/exports.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_edit(args: argparse.Namespace) -> int:
    config = load_edit_config()
    if args.mode not in config.supported_modes:
        raise SystemExit(f"Unsupported mode: {args.mode}. Supported: {config.supported_modes}")

    required = _MODE_REQUIRED_ASSETS[args.mode]
    task_name = f"edit_{args.mode}"
    context = create_run(args.project, args.episode, "edit_narration", task_name)
    run_dir = context.run_dir
    artifacts_dir = ensure_dir(run_dir / "artifacts" / "edit")
    reports_dir = ensure_dir(run_dir / "reports")
    log_path = run_dir / "log.txt"
    report_path = reports_dir / "edit_report.md"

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

    output_filename = "edit_preview.mp4" if args.mode == "preview_no_tts" else "final_draft.mp4"
    edit_video_path = artifacts_dir / output_filename
    timeline_json_path = artifacts_dir / "timeline.json"
    edit_manifest_path = artifacts_dir / "edit_manifest.json"

    outputs: dict[str, Any] = {
        "edit_report": str(report_path),
        "edit_preview_mp4" if args.mode == "preview_no_tts" else "final_draft_mp4": str(edit_video_path),
        "timeline_json": str(timeline_json_path),
        "edit_manifest": str(edit_manifest_path),
    }

    status = "failed"
    failure_reason: str | None = None
    library_path: str | None = None

    if asset_code != 0:
        failure_reason = asset_checks.get("failure_reason", "required assets missing")
        append_log(log_path, f"edit blocked: {failure_reason}")
    else:
        violations = check_no_forbidden_files(input_paths, config.forbidden_keywords)
        if violations:
            failure_reason = "forbidden keyword in input: " + "; ".join(violations)
            append_log(log_path, f"edit blocked: {failure_reason}")
        elif args.mode == "preview_no_tts":
            src_path = Path(_selected_asset_path(assets_payload, "yolo_compare_video"))
            target_w, target_h = [int(x) for x in config.output_resolution.split("x")]
            try:
                _render_preview_no_tts(src_path, edit_video_path, target_w, target_h, log_path)
                timeline_data = _build_timeline_json(src_path, context.run_id, args.mode)
                write_json(timeline_json_path, timeline_data)
                edit_manifest_data: dict[str, Any] = {
                    "run_id": context.run_id,
                    "mode": args.mode,
                    "voice_mode": "none",
                    "source_asset": "yolo_compare_video",
                    "output": str(edit_video_path),
                    "render_engine": "copy_or_ffmpeg",
                    "publish_level": "preview",
                    "not_final_reason": "TTS/subtitle/final edit not ready",
                }
                write_json(edit_manifest_path, edit_manifest_data)
                lib_path = _promote_to_library(context.run_id, args.project, args.episode, edit_video_path)
                library_path = str(lib_path)
                _register_asset(args.project, args.episode, context.run_id, lib_path)
                status = "success"
                append_log(log_path, f"render success: {edit_video_path} → {lib_path}")
                outputs["edit_preview_mp4"] = str(edit_video_path)
                outputs["library_path"] = library_path
            except Exception as exc:
                failure_reason = str(exc)
                append_log(log_path, f"render failed: {exc}")
        else:
            # final_with_voice: render engine not yet implemented
            status = "ready_to_render"
            append_log(log_path, f"contract check passed: mode={args.mode}, render engine not yet implemented for final_with_voice")

    write_json(run_dir / "outputs.json", outputs)
    config_summary = {
        "mode": args.mode,
        "resolution": config.output_resolution,
        "fps": config.output_fps,
        "voiceover_volume": config.voiceover_volume,
        "bgm_volume": config.bgm_volume,
    }
    build_edit_report(
        report_path,
        run_id=context.run_id,
        project=args.project,
        episode=args.episode,
        mode=args.mode,
        status=status,
        failure_reason=failure_reason,
        asset_checks=asset_checks,
        config_summary=config_summary,
        library_path=library_path,
    )
    manifest = read_json(run_dir / "manifest.json", {})
    manifest["status"] = status
    manifest["outputs"] = outputs
    manifest["reports"] = [str(report_path)]
    manifest["artifacts"] = [str(edit_video_path)] if edit_video_path.exists() else []
    manifest["failure_reason"] = failure_reason
    write_json(run_dir / "manifest.json", manifest)

    print(json.dumps({
        "edit_run_id": context.run_id,
        "run_dir": str(run_dir),
        "status": status,
        "mode": args.mode,
        "library_path": library_path,
        "failure_reason": failure_reason,
    }, ensure_ascii=False, indent=2))
    return 0 if status in ("success", "ready_to_render") else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "run":
        raise SystemExit(f"Unsupported command: {args.command}")
    return run_edit(args)


if __name__ == "__main__":
    raise SystemExit(main())
