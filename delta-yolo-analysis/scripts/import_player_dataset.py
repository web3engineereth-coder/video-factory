#!/usr/bin/env python3
"""Import a manually downloaded Roboflow YOLOv8 folder (when API/SSL download fails)."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from dataset_paths import DELTA_FORCE_RAW
from download_delta_force_player import find_dataset_root, install_dataset_root


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import Roboflow export (unzipped) into datasets_raw/delta-force-player-1487/"
    )
    parser.add_argument(
        "--source",
        required=True,
        help="Unzipped folder (contains data.yaml, train/, valid/, test/)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    source = Path(args.source).resolve()
    if not source.is_dir():
        raise SystemExit(f"Source not found: {source}")

    root = find_dataset_root(source)
    if root is None:
        raise SystemExit(
            f"No data.yaml under {source}\n"
            "Roboflow 网页 Export → YOLOv8 解压后，把含 data.yaml 的目录传给 --source"
        )

    print(f"Import from: {root}")
    print(f"Target:      {DELTA_FORCE_RAW}")
    install_dataset_root(root, DELTA_FORCE_RAW)

    if not (DELTA_FORCE_RAW / "data.yaml").is_file():
        raise SystemExit(f"Import failed: missing {DELTA_FORCE_RAW / 'data.yaml'}")

    print(f"OK: {DELTA_FORCE_RAW / 'data.yaml'}")


if __name__ == "__main__":
    main()
