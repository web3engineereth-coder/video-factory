#!/usr/bin/env python
from __future__ import annotations

import argparse
from pathlib import Path

from common import ROOT, project_path
from episode_utils import discover_episode_configs, episode_number_from_path, load_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="List episode production status.")
    parser.add_argument("--long", action="store_true", help="Show key paths for each episode.")
    return parser.parse_args()


def output_path(config: dict, key: str, fallback: str) -> Path:
    return project_path(config.get("outputs", {}).get(key, fallback))


def read_report_status(path: Path, marker: str = "- Result:") -> str:
    if not path.exists():
        return "missing"
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(marker):
            return line.split(":", 1)[1].strip()
    return "unknown"


def alignment_status(path: Path) -> str:
    if not path.exists():
        return "missing"
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("- Conclusion:"):
            return line.split(":", 1)[1].strip()
    return "unknown"


def status_for(config_path: Path) -> dict[str, str | Path]:
    config = load_json(config_path)
    episode = str(config.get("episode", episode_number_from_path(config_path))).zfill(2)
    series = str(config.get("series", "")).strip()
    title = str(config.get("title", "")).strip()
    label = str(config.get("label", f"{series} {episode}")).strip()
    if title.startswith(label) or (series and title.startswith(series)):
        name = title
    else:
        name = f"{label}｜{title}".strip(" ｜")
    input_path = project_path(config.get("input", f"input/raw{episode}.mp4"))
    script_path = project_path(config.get("script", f"content/scripts/episode{episode}.md"))
    cover = output_path(config, "cover", f"output/cover{episode}.png")
    publish = output_path(config, "publish", f"output/final_publish{episode}.mp4")
    alignment_report = output_path(config, "alignment_report", f"work/episode{episode}/alignment_report.md")
    publish_report = output_path(config, "publish_check_report", f"work/episode{episode}/publish_check_report.md")
    archive_dir = ROOT / "archive" / f"episode{episode}"
    archived_cover = archive_dir / "deliverables" / f"cover{episode}.png"
    archived_publish = archive_dir / "deliverables" / f"final_publish{episode}.mp4"
    archived = archived_cover.exists() and archived_publish.exists()
    align_result = alignment_status(alignment_report)
    publish_result = read_report_status(publish_report)
    if publish_report.exists() and publish_result == "PASS":
        state = "publish_pass"
    elif archived and not publish.exists():
        state = "archived"
    elif not input_path.exists():
        state = "missing_input"
    elif not script_path.exists():
        state = "missing_script"
    elif align_result not in {"PASS", "missing"}:
        state = "needs_alignment_review"
    elif publish.exists():
        state = "publish_exists"
    else:
        state = "ready_or_in_progress"
    return {
        "episode": episode,
        "name": name or f"episode{episode}",
        "state": state,
        "input": input_path,
        "script": script_path,
        "alignment": align_result,
        "publish_check": publish_result,
        "cover": "yes" if cover.exists() else "no",
        "publish": "yes" if publish.exists() else "no",
        "archive": "yes" if archived else "no",
        "config": config_path,
    }


def main() -> None:
    args = parse_args()
    configs = discover_episode_configs()
    if not configs:
        raise SystemExit("No episode configs found in content/episodes/.")
    rows = [status_for(path) for path in configs]
    print("EP  NAME                                  STATE                   ALIGN            PUBLISH_CHECK  COVER  PUBLISH  ARCHIVE")
    print("--  ------------------------------------  ----------------------  ---------------  -------------  -----  -------  -------")
    for row in rows:
        print(
            f"{row['episode']:>2}  {str(row['name'])[:36]:<36}  {row['state']:<22}  {row['alignment']:<15}  "
            f"{row['publish_check']:<13}  {row['cover']:<5}  {row['publish']:<7}  {row['archive']:<7}"
        )
        if args.long:
            print(f"    config: {Path(row['config']).relative_to(ROOT)}")
            print(f"    input:  {Path(row['input']).relative_to(ROOT) if Path(row['input']).is_relative_to(ROOT) else row['input']}")
            print(f"    script: {Path(row['script']).relative_to(ROOT) if Path(row['script']).is_relative_to(ROOT) else row['script']}")


if __name__ == "__main__":
    main()
