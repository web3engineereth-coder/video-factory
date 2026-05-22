#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from common import ROOT, project_path


DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"


def load_config(path: Path) -> dict[str, Any]:
    config_path = project_path(path)
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def episode_work_dir(config: dict[str, Any]) -> Path:
    episode = str(config.get("episode", "01")).zfill(2)
    return ROOT / "work" / f"episode{episode}"


def output_path(config: dict[str, Any], key: str, fallback: str) -> Path:
    return project_path(config.get("outputs", {}).get(key, fallback))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Parse the manual episode script into subtitle segments.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


def parse_script(script_path: Path) -> list[dict[str, Any]]:
    if not script_path.exists():
        raise SystemExit(f"Manual script not found: {script_path}")
    segments: list[dict[str, Any]] = []
    for line in script_path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        segments.append({"index": len(segments) + 1, "text": text})
    if not segments:
        raise SystemExit(f"No subtitle segments found in manual script: {script_path}")
    return segments


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    script_path = project_path(config.get("script", "content/scripts/episode01.md"))
    fallback = str(episode_work_dir(config) / "script_segments.json")
    output = output_path(config, "script_segments", fallback)
    output.parent.mkdir(parents=True, exist_ok=True)
    segments = parse_script(script_path)
    output.write_text(json.dumps(segments, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Parsed {len(segments)} manual script segments.")
    print(f"Script: {script_path}")
    print(f"Output: {output}")


if __name__ == "__main__":
    main()
