from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .path_resolver import get_project_root, load_simple_yaml
from .workflow_planner import run_validate


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="List and inspect all available workflows for a project/episode.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    list_parser = subparsers.add_parser("list", help="List all workflows and their current status.")
    list_parser.add_argument("--project", required=True)
    list_parser.add_argument("--episode", required=True)
    return parser.parse_args(argv)


def _classify_status(blockers: list[str]) -> str:
    for b in blockers:
        lower = b.lower()
        if "connectionrefused" in lower or "unreachable" in lower or "not reachable" in lower:
            return "blocked_external_service"
    for b in blockers:
        lower = b.lower()
        if "missing asset" in lower or "asset registered but" in lower:
            return "blocked_missing_assets"
    return "blocked"


def list_workflows(project: str, episode: str) -> list[dict[str, Any]]:
    workflows_dir = get_project_root() / "configs" / "workflows"
    results: list[dict[str, Any]] = []

    for config_path in sorted(workflows_dir.glob("*.yaml")):
        workflow_key = config_path.stem
        try:
            config = load_simple_yaml(config_path)
            actual_key = str(config.get("workflow_key", ""))
            if actual_key != workflow_key:
                results.append({
                    "workflow_key": workflow_key,
                    "file": config_path.name,
                    "status": "config_error",
                    "blockers": [f"workflow_key mismatch: file={workflow_key}, config says={actual_key}"],
                    "description": "",
                })
                continue

            validate_payload, code = run_validate(project, episode, workflow_key)
            blockers = validate_payload.get("blockers", [])

            if code == 0:
                status = "ready"
            else:
                status = _classify_status(blockers)

            results.append({
                "workflow_key": workflow_key,
                "file": config_path.name,
                "status": status,
                "blockers": blockers,
                "description": str(config.get("description", "")),
            })
        except Exception as exc:
            results.append({
                "workflow_key": workflow_key,
                "file": config_path.name,
                "status": "error",
                "blockers": [str(exc)],
                "description": "",
            })

    return results


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "list":
        raise SystemExit(f"Unsupported command: {args.command}")
    results = list_workflows(args.project, args.episode)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
