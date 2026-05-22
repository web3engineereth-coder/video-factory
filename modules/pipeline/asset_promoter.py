from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from .asset_registry import load_episode_assets, save_episode_assets
from .asset_report import build_asset_promote_report
from .path_resolver import ensure_dir, get_project_root, get_storage_runs_dir, load_simple_yaml
from .run_manager import create_run
from .workflow_state import read_json, write_json


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Promote successful workflow outputs into episode assets.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    promote_parser = subparsers.add_parser("promote", help="Promote one workflow run into episode asset library.")
    promote_parser.add_argument("--project", required=True)
    promote_parser.add_argument("--episode", required=True)
    promote_parser.add_argument("--workflow-run-id", default=None)
    promote_parser.add_argument("--workflow", default=None)
    promote_parser.add_argument("--latest-success", action="store_true")
    return parser.parse_args(argv)


def load_promote_config() -> dict[str, Any]:
    return load_simple_yaml(get_project_root() / "configs" / "asset_promote.yaml")


def append_log(log_path: Path, message: str) -> None:
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")


def hash_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def latest_success_workflow_run(project: str, episode: str, workflow_key: str) -> str:
    candidates = []
    for run_dir in sorted(get_storage_runs_dir().iterdir(), reverse=True):
        if not run_dir.is_dir():
            continue
        manifest = read_json(run_dir / "manifest.json", {})
        if manifest.get("project") != project or manifest.get("episode") != episode:
            continue
        if manifest.get("status") != "success":
            continue
        if manifest.get("inputs", {}).get("workflow_key") != workflow_key:
            continue
        candidates.append(run_dir.name)
    if not candidates:
        raise SystemExit(f"No successful workflow run found for {project}/{episode}/{workflow_key}")
    return candidates[0]


def inspect_workflow_run(workflow_run_id: str) -> dict[str, Any]:
    run_dir = get_storage_runs_dir() / workflow_run_id
    manifest = read_json(run_dir / "manifest.json", {})
    outputs = read_json(run_dir / "outputs.json", {})
    inspect_summary = {
        "workflow_status": str(manifest.get("status", "")),
        "workflow_can_enter_next_stage": False,
        "vertical_stack_compare_exists": False,
        "compare_summary_exists": False,
        "selected_evidence_frames_exists": False,
        "outputs_json_exists": (run_dir / "outputs.json").is_file(),
        "manifest_json_exists": (run_dir / "manifest.json").is_file(),
    }
    vertical = Path(str(outputs.get("vertical_stack_compare", "")))
    summary = Path(str(outputs.get("compare_summary", "")))
    evidence = Path(str(outputs.get("selected_evidence_frames", "")))
    inspect_summary["vertical_stack_compare_exists"] = vertical.is_file()
    inspect_summary["compare_summary_exists"] = summary.is_file()
    inspect_summary["selected_evidence_frames_exists"] = evidence.is_dir()
    inspect_summary["workflow_can_enter_next_stage"] = (
        inspect_summary["workflow_status"] == "success"
        and inspect_summary["vertical_stack_compare_exists"]
        and inspect_summary["compare_summary_exists"]
        and inspect_summary["selected_evidence_frames_exists"]
        and inspect_summary["outputs_json_exists"]
        and inspect_summary["manifest_json_exists"]
    )
    inspect_summary["outputs"] = outputs
    inspect_summary["run_dir"] = str(run_dir)
    return inspect_summary


def library_target_dir(project: str, episode: str, workflow_run_id: str) -> Path:
    return ensure_dir(get_project_root() / "storage" / "library" / "generated" / "clips" / "yolo" / project / episode / workflow_run_id)


def copy_asset(source: Path, target: Path) -> None:
    if source.is_dir():
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)
        return
    shutil.copy2(source, target)


def build_asset_manifest(project: str, episode: str, source_workflow_run_id: str, target_dir: Path, copied_assets: list[dict[str, Any]]) -> dict[str, Any]:
    assets = []
    for item in copied_assets:
        target_path = Path(item["path"])
        size_bytes = target_path.stat().st_size if target_path.is_file() else 0
        sha256 = hash_path(target_path) if target_path.is_file() else ""
        assets.append(
            {
                "key": item["key"],
                "type": item["type"],
                "path": item["path"],
                "sha256": sha256,
                "size_bytes": size_bytes,
                "source": item["source"],
            }
        )
    return {
        "project": project,
        "episode": episode,
        "source_workflow_run_id": source_workflow_run_id,
        "promoted_at": datetime.now().isoformat(),
        "assets": assets,
    }


def update_selected_assets(project: str, episode: str, copied_assets: list[dict[str, Any]], source_workflow_run_id: str) -> list[dict[str, Any]]:
    payload = load_episode_assets(project, episode)
    selected_assets = payload.get("selected_assets")
    if not isinstance(selected_assets, list):
        selected_assets = []
    selected_map = {str(item.get("key", "")): item for item in selected_assets if isinstance(item, dict)}
    updated_items: list[dict[str, Any]] = []
    for item in copied_assets:
        if item["key"] not in {"yolo_compare_video", "yolo_evidence_frames", "yolo_compare_summary"}:
            continue
        entry = {
            "key": item["key"],
            "type": item["type"],
            "path": item["path"],
            "source_workflow_run_id": source_workflow_run_id,
            "description": item["description"],
            "status": "ready",
        }
        selected_map[item["key"]] = entry
        updated_items.append(entry)
    payload["selected_assets"] = list(selected_map.values())
    save_episode_assets(project, episode, payload)
    return updated_items


def promote(args: argparse.Namespace) -> int:
    source_workflow_run_id = args.workflow_run_id
    if not source_workflow_run_id:
        if not args.workflow or not args.latest_success:
            raise SystemExit("Use --workflow-run-id or --workflow + --latest-success.")
        source_workflow_run_id = latest_success_workflow_run(args.project, args.episode, args.workflow)

    inspect_summary = inspect_workflow_run(source_workflow_run_id)
    promote_context = create_run(args.project, args.episode, "asset_promote", f"asset_promote_{source_workflow_run_id}")
    promote_run_id = promote_context.run_id
    run_dir = promote_context.run_dir
    report_path = run_dir / "reports" / "asset_promote_report.md"
    log_path = run_dir / "log.txt"
    append_log(log_path, f"promote source workflow run: {source_workflow_run_id}")

    manifest = read_json(run_dir / "manifest.json", {})
    manifest["inputs"] = {
        "project": args.project,
        "episode": args.episode,
        "source_workflow_run_id": source_workflow_run_id,
    }

    if not inspect_summary["workflow_can_enter_next_stage"]:
        manifest["status"] = "failed"
        write_json(run_dir / "manifest.json", manifest)
        write_json(run_dir / "outputs.json", {})
        build_asset_promote_report(
            report_path,
            promote_run_id=promote_run_id,
            project=args.project,
            episode=args.episode,
            source_workflow_run_id=source_workflow_run_id,
            inspect_summary=inspect_summary,
            copied_assets=[],
            updated_assets=[],
            success=False,
            next_action="Fix workflow output completeness before promote.",
        )
        print(json.dumps({"promote_run_id": promote_run_id, "status": "failed", "run_dir": str(run_dir)}, ensure_ascii=False, indent=2))
        return 1

    outputs = inspect_summary["outputs"]
    workflow_key = read_json(get_storage_runs_dir() / source_workflow_run_id / "inputs.json", {}).get("workflow_key", "delta_yolo_compare")
    config = load_promote_config()
    workflow_conf = config.get("workflows", {}).get(workflow_key, {})
    assets_conf = workflow_conf.get("promote_assets", [])
    target_dir = library_target_dir(args.project, args.episode, source_workflow_run_id)

    copied_assets: list[dict[str, Any]] = []
    for entry in assets_conf:
        if not isinstance(entry, dict):
            continue
        source = Path(str(outputs.get(str(entry.get("output_key", "")), "")))
        target = target_dir / str(entry.get("target_name", ""))
        copy_asset(source, target)
        copied_assets.append(
            {
                "key": str(entry.get("key", "")),
                "type": str(entry.get("type", "")),
                "path": str(target),
                "source": str(source),
                "description": str(entry.get("description", "")),
            }
        )
        append_log(log_path, f"copied asset: {source} -> {target}")

    asset_manifest = build_asset_manifest(args.project, args.episode, source_workflow_run_id, target_dir, copied_assets)
    asset_manifest_path = target_dir / "asset_manifest.json"
    write_json(asset_manifest_path, asset_manifest)
    copied_assets.append(
        {
            "key": "asset_manifest",
            "type": "report",
            "path": str(asset_manifest_path),
            "source": str(asset_manifest_path),
            "description": "Episode promoted asset manifest",
        }
    )

    updated_assets = update_selected_assets(args.project, args.episode, copied_assets, source_workflow_run_id)
    outputs_payload = {
        "promoted_library_dir": str(target_dir),
        "asset_manifest": str(asset_manifest_path),
        "promoted_vertical_stack_compare": str(target_dir / "vertical_stack_compare.mp4"),
        "promoted_selected_evidence_frames": str(target_dir / "selected_evidence_frames"),
        "promoted_compare_summary": str(target_dir / "compare_summary.md"),
        "asset_promote_report": str(report_path),
    }
    write_json(run_dir / "outputs.json", outputs_payload)
    build_asset_promote_report(
        report_path,
        promote_run_id=promote_run_id,
        project=args.project,
        episode=args.episode,
        source_workflow_run_id=source_workflow_run_id,
        inspect_summary=inspect_summary,
        copied_assets=copied_assets,
        updated_assets=updated_assets,
        success=True,
        next_action="Subsequent workflows should read selected_assets from episode assets.yaml instead of guessing storage/runs paths.",
    )
    manifest["status"] = "success"
    manifest["outputs"] = outputs_payload
    manifest["reports"] = [str(report_path)]
    manifest["artifacts"] = [item["path"] for item in copied_assets]
    write_json(run_dir / "manifest.json", manifest)
    print(json.dumps({"promote_run_id": promote_run_id, "status": "success", "run_dir": str(run_dir)}, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "promote":
        raise SystemExit(f"Unsupported command: {args.command}")
    return promote(args)


if __name__ == "__main__":
    raise SystemExit(main())
