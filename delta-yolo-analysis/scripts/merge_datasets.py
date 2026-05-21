#!/usr/bin/env python3
"""Merge raw datasets into datasets/player_merged (player class only)."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import yaml

from dataset_paths import (
    DELTA_FORCE_RAW,
    PLAYER_LIKE_LABELS,
    PLAYER_MERGED,
    PROJECT_ROOT,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Merge datasets for player training.")
    parser.add_argument(
        "--mode",
        choices=["player"],
        default="player",
        help="Only player mode is supported.",
    )
    parser.add_argument(
        "--source",
        default=str(DELTA_FORCE_RAW),
        help="Source dataset root (default: datasets_raw/delta-force-player-1487)",
    )
    return parser.parse_args()


def load_name_map(data_yaml: Path) -> dict[str, int]:
    with open(data_yaml, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    names = data.get("names") or {}
    name_to_id: dict[str, int] = {}
    if isinstance(names, dict):
        for k, v in names.items():
            name_to_id[str(v)] = int(k)
    elif isinstance(names, list):
        for i, v in enumerate(names):
            name_to_id[str(v)] = int(i)
    return name_to_id


def remap_label_line(line: str, id_map: dict[int, int]) -> str | None:
    parts = line.strip().split()
    if len(parts) < 5:
        return None
    try:
        cid = int(float(parts[0]))
    except ValueError:
        return None
    new_id = id_map.get(cid)
    if new_id is None:
        return None
    parts[0] = str(new_id)
    return " ".join(parts)


def remap_label_file(src: Path, dst: Path, id_map: dict[int, int]) -> None:
    if not src.is_file():
        return
    lines_out: list[str] = []
    for line in src.read_text(encoding="utf-8", errors="replace").splitlines():
        mapped = remap_label_line(line, id_map)
        if mapped:
            lines_out.append(mapped)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(lines_out) + ("\n" if lines_out else ""), encoding="utf-8")


def copy_split(
    src_root: Path,
    dst_root: Path,
    split_src: str,
    split_dst: str,
    name_to_id: dict[str, int],
) -> tuple[int, int]:
    """Copy images and remapped labels. Returns (images, labels)."""
    src_images = src_root / split_src / "images"
    src_labels = src_root / split_src / "labels"
    if not src_images.is_dir():
        # YOLO layout from Roboflow: train/images directly under split
        alt = src_root / split_src
        if (alt / "images").is_dir():
            src_images = alt / "images"
            src_labels = alt / "labels"
        else:
            return 0, 0

    dst_images = dst_root / split_dst / "images"
    dst_labels = dst_root / split_dst / "labels"
    dst_images.mkdir(parents=True, exist_ok=True)
    dst_labels.mkdir(parents=True, exist_ok=True)

    # Delta force: single class player -> everything maps to 0
    id_map = {old_id: 0 for old_id in name_to_id.values()} if name_to_id else {0: 0}

    img_count = 0
    for img in sorted(src_images.iterdir()):
        if img.suffix.lower() not in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}:
            continue
        stem = img.stem
        dst_img = dst_images / f"{src_root.name}_{stem}{img.suffix.lower()}"
        shutil.copy2(img, dst_img)
        lbl_src = src_labels / f"{stem}.txt"
        lbl_dst = dst_labels / f"{src_root.name}_{stem}.txt"
        remap_label_file(lbl_src, lbl_dst, id_map)
        img_count += 1

    lbl_count = sum(1 for _ in dst_labels.glob("*.txt"))
    return img_count, lbl_count


def write_player_data_yaml(target: Path) -> None:
    data = {
        "path": str(target.resolve()),
        "train": "train/images",
        "val": "valid/images",
        "test": "test/images",
        "names": {0: "player"},
        "nc": 1,
    }
    with open(target / "data.yaml", "w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, sort_keys=False, default_flow_style=False)


def main() -> None:
    args = parse_args()
    if args.mode != "player":
        raise SystemExit("Only --mode player is supported.")

    src = Path(args.source).resolve()
    if not (src / "data.yaml").is_file():
        raise SystemExit(f"Source data.yaml not found: {src / 'data.yaml'}")

    if PLAYER_MERGED.exists():
        shutil.rmtree(PLAYER_MERGED)
    PLAYER_MERGED.mkdir(parents=True)

    name_to_id = load_name_map(src / "data.yaml")
    print(f"Source: {src}")
    print(f"Classes: {name_to_id}")

    totals: dict[str, dict[str, int]] = {}
    for src_split, dst_split in (
        ("train", "train"),
        ("valid", "valid"),
        ("val", "valid"),
        ("test", "test"),
    ):
        if src_split == "val" and (src / "valid").is_dir():
            continue
        if src_split == "valid" and totals.get("valid"):
            continue
        n_img, n_lbl = copy_split(src, PLAYER_MERGED, src_split, dst_split, name_to_id)
        if n_img:
            totals[dst_split] = {"images": n_img, "labels": n_lbl}

    write_player_data_yaml(PLAYER_MERGED)
    print(f"OK: merged dataset -> {PLAYER_MERGED}")
    for split, counts in totals.items():
        print(f"  {split}: {counts['images']} images, {counts['labels']} labels")


if __name__ == "__main__":
    main()
