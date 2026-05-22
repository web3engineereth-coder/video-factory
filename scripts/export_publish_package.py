#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any

from common import ROOT, project_path


DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export a ready-to-upload publish package.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


def load_config(path: Path) -> dict[str, Any]:
    config_path = project_path(path)
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def episode(config: dict[str, Any]) -> str:
    return str(config.get("episode", "01")).zfill(2)


def output_path(config: dict[str, Any], key: str, fallback: str) -> Path:
    return project_path(config.get("outputs", {}).get(key, fallback))


def copy_required(source: Path, destination: Path) -> None:
    if not source.exists():
        raise SystemExit(f"Required publish asset not found: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.resolve() != destination.resolve():
        shutil.copyfile(source, destination)


def default_description(config: dict[str, Any]) -> str:
    configured = config.get("description")
    if isinstance(configured, str) and configured.strip():
        return configured.strip() + "\n"
    series = str(config.get("series", "")).strip()
    title = str(config.get("title", "")).strip()
    subtitle = str(config.get("subtitle", "")).strip()
    author = str(config.get("author", "")).strip()
    label = str(config.get("label", f"{series} {episode(config)}")).strip()
    return "\n".join(
        line for line in [
            label,
            "",
            title,
            subtitle,
            "",
            "不是推荐买币，也不是讲口号。",
            "这一期先把 Web3 背后的规则讲成人话。",
            "",
            author,
        ] if line is not None
    ).strip() + "\n"


def default_hashtags(config: dict[str, Any]) -> str:
    tags = config.get("hashtags")
    if isinstance(tags, list) and tags:
        return " ".join(str(tag).strip() for tag in tags if str(tag).strip()) + "\n"
    return "#Web3 #Web3经典错觉 #区块链 #数字资产 #个人知识博主 #inlook\n"


def write_package_report(package_dir: Path, copied: dict[str, Path], config: dict[str, Any]) -> None:
    lines = [
        "# Publish Package Report",
        "",
        f"- Episode: {episode(config)}",
        f"- Series: {config.get('series', '')}",
        f"- Title: {config.get('title', '')}",
        f"- Subtitle: {config.get('subtitle', '')}",
        "",
        "## Files",
    ]
    lines.extend(f"- {name}: `{path.name}`" for name, path in copied.items())
    lines += [
        "",
        "## Upload Pair",
        "",
        f"- Video: `{copied['video'].name}`",
        f"- Cover: `{copied['cover'].name}`",
    ]
    (package_dir / "check_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    ep = episode(config)
    package_dir = output_path(config, "publish_package", f"output/publish_package/episode{ep}")
    publish = output_path(config, "publish", f"output/final_publish{ep}.mp4")
    cover = output_path(config, "cover", f"output/cover{ep}.png")
    publish_report = output_path(config, "publish_check_report", f"work/episode{ep}/publish_check_report.md")
    package_dir.mkdir(parents=True, exist_ok=True)

    copied = {
        "video": package_dir / publish.name,
        "cover": package_dir / cover.name,
        "title": package_dir / "title.txt",
        "description": package_dir / "description.txt",
        "hashtags": package_dir / "hashtags.txt",
    }
    copy_required(publish, copied["video"])
    copy_required(cover, copied["cover"])
    copied["title"].write_text(f"{config.get('title', '')}\n", encoding="utf-8")
    copied["description"].write_text(default_description(config), encoding="utf-8")
    copied["hashtags"].write_text(default_hashtags(config), encoding="utf-8")
    if publish_report.exists():
        shutil.copyfile(publish_report, package_dir / "publish_check_report.md")
    write_package_report(package_dir, copied, config)
    print(f"Publish package: {package_dir}")
    for name, path in copied.items():
        print(f"- {name}: {path}")


if __name__ == "__main__":
    main()
