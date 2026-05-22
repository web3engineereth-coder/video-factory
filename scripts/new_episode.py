#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
from pathlib import Path

from common import ROOT
from episode_utils import build_episode_config, episode_config_path, episode_script_path, normalize_episode


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scaffold a new episode config and manual script.")
    parser.add_argument("--episode", required=True, help="Episode number, for example: 02")
    parser.add_argument("--title", default="新的封面标题")
    parser.add_argument("--subtitle", default="新的封面副标题")
    parser.add_argument("--force", action="store_true", help="Overwrite generated files if they already exist.")
    return parser.parse_args()


def write_text_file(path: Path, content: str, *, force: bool) -> bool:
    if path.exists() and not force:
        print(f"Exists, skipped: {path}")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"Wrote: {path}")
    return True


def script_template(episode: str, title: str, subtitle: str) -> str:
    return "\n".join(
        [
            f"# Web3 经典错觉 {episode}",
            "",
            f"# 标题：{title}",
            f"# 副标题：{subtitle}",
            "# 每一行写一句短字幕，空行忽略，# 开头为注释。",
            "",
            "在这里写第 1 句口播。",
            "在这里写第 2 句口播。",
            "在这里写第 3 句口播。",
            "",
        ]
    )


def main() -> None:
    args = parse_args()
    episode = normalize_episode(args.episode)
    config_path = episode_config_path(episode)
    script_path = episode_script_path(episode)
    config = build_episode_config(episode, title=args.title, subtitle=args.subtitle)

    write_text_file(
        config_path,
        json.dumps(config, ensure_ascii=False, indent=2) + "\n",
        force=args.force,
    )
    write_text_file(script_path, script_template(episode, args.title, args.subtitle), force=args.force)
    (ROOT / "work" / f"episode{episode}").mkdir(parents=True, exist_ok=True)
    (ROOT / "output" / "publish_package" / f"episode{episode}").mkdir(parents=True, exist_ok=True)

    print("\nNext steps:")
    print(f"1. Put raw video at: input/raw{episode}.mp4")
    print(f"2. Edit manual script: {script_path.relative_to(ROOT)}")
    print(f"3. Run prepare: uv run scripts/pipeline.py --config {config_path.relative_to(ROOT)} --stage prepare")
    print(f"4. Run publish: uv run scripts/pipeline.py --config {config_path.relative_to(ROOT)} --stage publish")


if __name__ == "__main__":
    main()
