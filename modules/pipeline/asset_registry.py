from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .path_resolver import get_project_root, load_simple_yaml


def episode_assets_path(project: str, episode: str) -> Path:
    return get_project_root() / "projects" / project / "episodes" / episode / "assets.yaml"


def load_episode_assets(project: str, episode: str) -> dict[str, Any]:
    return load_simple_yaml(episode_assets_path(project, episode))


def _yaml_scalar(value: Any) -> str:
    if value is None:
        return '""'
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value)
    if text == "" or any(ch in text for ch in [":", "#", "{", "}", "[", "]"]) or text.startswith(" ") or text.endswith(" "):
        return json.dumps(text, ensure_ascii=False)
    return text


def _dump_yaml(data: Any, indent: int = 0) -> list[str]:
    prefix = " " * indent
    if isinstance(data, dict):
        lines: list[str] = []
        for key, value in data.items():
            if isinstance(value, (dict, list)):
                lines.append(f"{prefix}{key}:")
                lines.extend(_dump_yaml(value, indent + 2))
            else:
                lines.append(f"{prefix}{key}: {_yaml_scalar(value)}")
        return lines
    if isinstance(data, list):
        lines = []
        for item in data:
            if isinstance(item, dict):
                if not item:
                    lines.append(f"{prefix}- {{}}")
                    continue
                first = True
                for key, value in item.items():
                    if first and not isinstance(value, (dict, list)):
                        lines.append(f"{prefix}- {key}: {_yaml_scalar(value)}")
                        first = False
                    else:
                        if first:
                            lines.append(f"{prefix}- {key}:")
                            lines.extend(_dump_yaml(value, indent + 4))
                            first = False
                        else:
                            if isinstance(value, (dict, list)):
                                lines.append(f"{prefix}  {key}:")
                                lines.extend(_dump_yaml(value, indent + 4))
                            else:
                                lines.append(f"{prefix}  {key}: {_yaml_scalar(value)}")
            elif isinstance(item, list):
                lines.append(f"{prefix}-")
                lines.extend(_dump_yaml(item, indent + 2))
            else:
                lines.append(f"{prefix}- {_yaml_scalar(item)}")
        return lines
    return [f"{prefix}{_yaml_scalar(data)}"]


def save_episode_assets(project: str, episode: str, payload: dict[str, Any]) -> None:
    path = episode_assets_path(project, episode)
    path.write_text("\n".join(_dump_yaml(payload)) + "\n", encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect episode asset registry.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    list_parser = subparsers.add_parser("list", help="List registered assets for one episode.")
    list_parser.add_argument("--project", required=True)
    list_parser.add_argument("--episode", required=True)
    return parser.parse_args(argv)


def flatten_assets(payload: dict[str, Any]) -> dict[str, Any]:
    selected = payload.get("selected_assets", [])
    selected_map = {}
    if isinstance(selected, list):
        for item in selected:
            if isinstance(item, dict):
                selected_map[str(item.get("key", ""))] = item
    return {
        "input_video": payload.get("input_video", {}),
        "models": payload.get("models", {}),
        "selected_assets": selected,
        "yolo_compare_video": selected_map.get("yolo_compare_video", {}),
        "evidence_frames": selected_map.get("yolo_evidence_frames", {}),
        "voiceover_audio": selected_map.get("voiceover_audio", {}),
        "voiceover_script": selected_map.get("voiceover_script", {}),
        "reports": {
            "yolo_compare_summary": selected_map.get("yolo_compare_summary", {}),
            "yolo_workflow_report": selected_map.get("yolo_workflow_report", {}),
            "tts_manifest": selected_map.get("tts_manifest", {}),
        },
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "list":
        raise SystemExit(f"Unsupported command: {args.command}")
    payload = flatten_assets(load_episode_assets(args.project, args.episode))
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
