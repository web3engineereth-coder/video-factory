#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any

from common import ROOT, project_path


DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"
FONT_GROUPS = {
    "Chinese title": [
        "SourceHanSansSC-Heavy.otf",
        "SourceHanSansCN-Heavy.otf",
        "SourceHanSansSC-Bold.otf",
        "SourceHanSansCN-Bold.otf",
        "SourceHanSansSC-Medium.otf",
        "SourceHanSansCN-Medium.otf",
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansCN-Regular.otf",
    ],
    "Chinese body": [
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansCN-Regular.otf",
        "SourceHanSansSC-Normal.otf",
        "SourceHanSansSC-Medium.otf",
    ],
    "Latin": [
        "NotoSans-Regular.ttf",
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansCN-Regular.otf",
    ],
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check local assets and tools for an episode config.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


def load_config(path: Path) -> dict[str, Any]:
    config_path = project_path(path)
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def check_file(label: str, path: Path, *, required: bool = True) -> bool:
    exists = path.exists()
    status = "OK" if exists else ("MISSING" if required else "optional missing")
    print(f"{status}: {label}: {path}")
    return exists or not required


def check_font_group(label: str, candidates: list[str]) -> bool:
    font_dir = ROOT / "assets" / "fonts"
    found = next((font_dir / name for name in candidates if (font_dir / name).exists()), None)
    if found:
        print(f"OK: {label} font: {found}")
        return True
    existing = sorted(path.name for path in font_dir.iterdir() if path.is_file()) if font_dir.exists() else []
    print(f"MISSING: {label} font")
    print("  candidates:")
    for name in candidates:
        print(f"  - assets/fonts/{name}")
    print("  existing:")
    if existing:
        for name in existing:
            print(f"  - assets/fonts/{name}")
    else:
        print("  (none)")
    return False


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    ok = True

    print(f"Checking config: {project_path(args.config)}")
    ok &= shutil.which("ffmpeg") is not None
    print(f"{'OK' if shutil.which('ffmpeg') else 'MISSING'}: ffmpeg")
    ok &= shutil.which("ffprobe") is not None
    print(f"{'OK' if shutil.which('ffprobe') else 'MISSING'}: ffprobe")

    episode = str(config.get("episode", "01")).zfill(2)
    ok &= check_file("input video", project_path(config.get("input", f"input/raw{episode}.mp4")))
    ok &= check_file("avatar", project_path(config.get("avatar", "assets/images/shen.png")))

    for label, candidates in FONT_GROUPS.items():
        ok &= check_font_group(label, candidates)

    endcard = config.get("endcard", {})
    audio = endcard.get("audio")
    if audio:
        check_file("endcard audio", project_path(audio), required=False)

    for script in [
        "scripts/make_video.py",
        "scripts/analyze_content.py",
        "scripts/generate_cover.py",
        "scripts/generate_opening.py",
        "scripts/generate_quote_card.py",
        "scripts/burn_subtitles.py",
        "scripts/generate_endcard.py",
        "scripts/assemble_video.py",
    ]:
        ok &= check_file("script", ROOT / script)

    if not ok:
        raise SystemExit("Asset check failed.")
    print("Asset check passed.")


if __name__ == "__main__":
    main()
