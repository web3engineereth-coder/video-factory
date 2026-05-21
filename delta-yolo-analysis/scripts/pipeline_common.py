"""Shared paths and discovery for delta-yolo-analysis pipeline."""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".MP4", ".MOV", ".MKV"}
SLOT_PATTERN = re.compile(r"^video_(\d+)$", re.IGNORECASE)


def input_dir() -> Path:
    return PROJECT_ROOT / "input"


def output_root() -> Path:
    return PROJECT_ROOT / "output"


def slot_output_dir(slot: str) -> Path:
    return output_root() / slot


def discover_videos() -> list[tuple[str, Path]]:
    """Return ordered (slot_name, video_path) pairs, e.g. video_01, video_02."""
    inp = input_dir()
    if not inp.is_dir():
        return []

    named = [
        p
        for p in inp.iterdir()
        if p.is_file() and p.suffix in VIDEO_EXTENSIONS and SLOT_PATTERN.match(p.stem)
    ]
    if named:
        named.sort(key=lambda p: int(SLOT_PATTERN.match(p.stem).group(1)))
        return [(p.stem, p.resolve()) for p in named]

    others = sorted(
        p.resolve()
        for p in inp.iterdir()
        if p.is_file() and p.suffix in VIDEO_EXTENSIONS
    )
    return [(f"video_{idx:02d}", path) for idx, path in enumerate(others, start=1)]


def _legacy_stems(input_video: Path) -> list[str]:
    stems: list[str] = []
    for candidate in (input_video, input_video.resolve()):
        if candidate.stem not in stems:
            stems.append(candidate.stem)
    if input_video.is_symlink():
        target = Path(os.readlink(input_video))
        if not target.is_absolute():
            target = (input_video.parent / target).resolve()
        if target.stem not in stems:
            stems.append(target.stem)
    return stems


def migrate_legacy_yolo(slot: str, input_video: Path, out_dir: Path) -> bool:
    """Link/copy legacy flat output/*_annotated.mp4 into output/video_xx/."""
    migrated = False
    out_dir.mkdir(parents=True, exist_ok=True)
    target_ann = out_dir / "annotated.mp4"
    target_report = out_dir / "report.json"

    for stem in _legacy_stems(input_video):
        legacy_ann = output_root() / f"{stem}_annotated.mp4"
        legacy_report = output_root() / f"{stem}_report.json"

        if legacy_ann.is_file() and not target_ann.is_file():
            try:
                target_ann.symlink_to(legacy_ann.resolve())
            except OSError:
                shutil.copy2(legacy_ann, target_ann)
            migrated = True

        if legacy_report.is_file() and not target_report.is_file():
            shutil.copy2(legacy_report, target_report)
            migrated = True

        if target_ann.is_file() and target_report.is_file():
            break

    return migrated


def has_yolo_outputs(out_dir: Path) -> bool:
    ann = out_dir / "annotated.mp4"
    return ann.exists() and ann.stat().st_size > 1024


BGM_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".flac"}


def _find_assets_bgm() -> Path | None:
    assets = PROJECT_ROOT.parent / "assets" / "bgm"
    if not assets.is_dir():
        return None
    for name in ("bgm.mp3", "bgm.wav", "bgm.m4a"):
        candidate = assets / name
        if candidate.is_file():
            return candidate
    for path in sorted(assets.iterdir()):
        if path.is_file() and path.suffix.lower() in BGM_EXTENSIONS:
            return path
    return None


def ensure_bgm() -> tuple[Path | None, bool, str | None]:
    """Return (bgm_path, copied_from_assets, source_label)."""
    local = PROJECT_ROOT / "bgm" / "bgm.mp3"
    if local.is_file() and local.stat().st_size > 0:
        return local, False, str(local)

    found = _find_assets_bgm()
    if found:
        local.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(found, local)
        return local, True, str(found)
    return None, False, None


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
