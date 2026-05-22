#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MUSIC_METADATA = ROOT / "assets" / "music" / "metadata.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Select a compliant BGM track for a video.")
    parser.add_argument("video_dir", type=Path, help="Path like videos/2026-05-18 ChatGPT Plus 免费了 先别激动.")
    return parser.parse_args()


def project_path(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


def display_path(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalize_use_case(track: dict) -> set[str]:
    values = track.get("use_case", [])
    if not isinstance(values, list):
        return set()
    return {str(value) for value in values}


def main() -> None:
    args = parse_args()
    video_dir = project_path(args.video_dir)
    meta_path = video_dir / "meta.json"
    meta = load_json(meta_path)
    music = meta.setdefault("music", {})
    music.setdefault("enabled", True)
    music.setdefault("track_id", "")
    music.setdefault("path", "")

    library = load_json(MUSIC_METADATA)
    tracks = library.get("tracks", []) if isinstance(library, dict) else []
    desired_type = str(meta.get("type") or meta.get("template") or "default")
    desired_mood = str(music.get("mood") or "")

    selected = None
    for track in tracks:
        if not track.get("safe_to_publish", False):
            continue
        use_case = normalize_use_case(track)
        if desired_type in use_case:
            selected = track
            break
    if selected is None and desired_mood:
        for track in tracks:
            if not track.get("safe_to_publish", False):
                continue
            path_text = str(track.get("path", ""))
            track_id = str(track.get("id", ""))
            if desired_mood in path_text or desired_mood in track_id:
                selected = track
                break

    if selected is None:
        music["track_id"] = ""
        music["path"] = ""
        save_json(meta_path, meta)
        print("未找到合规 BGM，本期不加背景音乐。")
        return

    music["track_id"] = str(selected.get("id", ""))
    music["path"] = str(selected.get("path", ""))
    if "default_volume" in selected and not music.get("volume"):
        music["volume"] = float(selected["default_volume"])
    save_json(meta_path, meta)

    track_path = ROOT / music["path"]
    if not track_path.exists():
        print(f"selected music metadata only: {music['track_id']} (missing file: {music['path']})")
    else:
        print(f"selected music: {music['track_id']} -> {display_path(track_path)}")


if __name__ == "__main__":
    main()
