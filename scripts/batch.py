#!/usr/bin/env python
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from common import ROOT
from episode_utils import discover_episode_configs, episode_config_path, episode_number_from_path, normalize_episode


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run pipeline stages for multiple episodes.")
    parser.add_argument("--stage", choices=["prepare", "publish", "review", "export", "all"], required=True)
    parser.add_argument("--episodes", default=None, help="Comma-separated episode numbers, e.g. 02,03. Defaults to all configs.")
    parser.add_argument("--keep-going", action="store_true", help="Continue after one episode fails.")
    return parser.parse_args()


def selected_configs(episodes: str | None) -> list[Path]:
    if not episodes:
        return discover_episode_configs()
    configs: list[Path] = []
    for value in episodes.split(","):
        episode = normalize_episode(value)
        path = episode_config_path(episode)
        if not path.exists():
            raise SystemExit(f"Episode config not found: {path}")
        configs.append(path)
    return configs


def main() -> None:
    args = parse_args()
    configs = selected_configs(args.episodes)
    if not configs:
        raise SystemExit("No episode configs found.")
    failures: list[tuple[str, int]] = []
    for config in configs:
        episode = episode_number_from_path(config)
        print(f"\n===== Episode {episode} / stage={args.stage} =====")
        result = subprocess.run(
            [sys.executable, "scripts/pipeline.py", "--config", str(config), "--stage", args.stage],
            cwd=ROOT,
        )
        if result.returncode != 0:
            failures.append((episode, result.returncode))
            if not args.keep_going:
                raise SystemExit(result.returncode)
    if failures:
        print("\nBatch completed with failures:")
        for episode, code in failures:
            print(f"- episode {episode}: exit {code}")
        raise SystemExit(1)
    print("\nBatch completed successfully.")


if __name__ == "__main__":
    main()
