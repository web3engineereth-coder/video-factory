#!/usr/bin/env python3
"""Download Delta force (player) dataset from Roboflow into datasets_raw/."""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

from dataset_paths import (
    DELTA_FORCE_RAW,
    ROBOFLOW_PROJECT_DEFAULT,
    ROBOFLOW_VERSION_DEFAULT,
    ROBOFLOW_WORKSPACE_DEFAULT,
)


def require_api_key() -> str:
    key = os.environ.get("ROBOFLOW_API_KEY", "").strip()
    if not key:
        raise SystemExit(
            "请先设置 ROBOFLOW_API_KEY\n\n"
            "  export ROBOFLOW_API_KEY=\"your_key_here\"\n"
            "  uv run python scripts/download_delta_force_player.py"
        )
    return key


def find_dataset_root(base: Path, max_depth: int = 4) -> Path | None:
    """Find folder that contains data.yaml (base, children, or shallow walk)."""
    base = base.resolve()
    if not base.is_dir():
        return None
    if (base / "data.yaml").is_file():
        return base
    for child in sorted(base.iterdir()):
        if child.is_dir() and (child / "data.yaml").is_file():
            return child
    if max_depth <= 0:
        return None
    for child in sorted(base.iterdir()):
        if child.is_dir():
            found = find_dataset_root(child, max_depth=max_depth - 1)
            if found is not None:
                return found
    return None


def print_manual_fallback() -> None:
    print(
        "\n手动导入（API/SSL 失败时）：\n"
        "  1. Roboflow 网页 → Delta force → Export → YOLOv8 → 下载 zip\n"
        "  2. 解压到任意目录\n"
        "  3. 运行:\n"
        "     uv run python scripts/import_player_dataset.py --source /path/to/unzipped\n"
    )


def install_dataset_root(source: Path, target: Path) -> None:
    """Move/copy dataset from source into target without parent-into-child errors."""
    source = source.resolve()
    target = target.resolve()
    parent = target.parent

    if source == parent:
        # Roboflow unpacked directly into datasets_raw/ — relocate contents only.
        target.mkdir(parents=True, exist_ok=True)
        for item in parent.iterdir():
            if item.name in {target.name, ".gitkeep"}:
                continue
            if item.name.startswith("."):
                continue
            dest = target / item.name
            if dest.exists():
                if dest.is_dir():
                    shutil.rmtree(dest)
                else:
                    dest.unlink()
            shutil.move(str(item), str(dest))
        return

    if source == target:
        return

    if target.exists():
        shutil.rmtree(target)
    shutil.move(str(source), str(target))


def main() -> None:
    api_key = require_api_key()
    workspace = os.environ.get("ROBOFLOW_WORKSPACE", ROBOFLOW_WORKSPACE_DEFAULT).strip()
    project_slug = os.environ.get("ROBOFLOW_PROJECT", ROBOFLOW_PROJECT_DEFAULT).strip()
    version_num = int(os.environ.get("ROBOFLOW_VERSION", ROBOFLOW_VERSION_DEFAULT))

    try:
        from roboflow import Roboflow
    except ImportError as exc:
        raise SystemExit("缺少 roboflow 包。请运行: uv add roboflow") from exc

    print(f"Workspace: {workspace}")
    print(f"Project:   {project_slug}")
    print(f"Version:   {version_num}")
    print(f"Target:    {DELTA_FORCE_RAW}")

    parent = DELTA_FORCE_RAW.parent
    parent.mkdir(parents=True, exist_ok=True)

    rf = Roboflow(api_key=api_key)
    project = rf.workspace(workspace).project(project_slug)
    version = project.version(version_num)

    # Same as Roboflow docs: version.download("yolov8")
    # Do NOT pre-create location — SDK skips download if path exists (overwrite=False).
    print("Downloading (Roboflow default, overwrite=True)...")

    dataset = None
    last_err: Exception | None = None
    for attempt in range(1, 6):
        try:
            dataset = version.download("yolov8", overwrite=True)
            break
        except Exception as exc:
            last_err = exc
            err_name = type(exc).__name__
            retryable = any(
                token in str(exc).lower()
                for token in ("ssl", "connection", "timeout", "eof", "reset")
            )
            if attempt < 5 and retryable:
                wait = attempt * 3
                print(f"Download failed ({err_name}), retry {attempt}/5 in {wait}s...")
                time.sleep(wait)
                continue
            print_manual_fallback()
            raise SystemExit(f"Roboflow 下载失败: {exc}") from exc

    if dataset is None:
        print_manual_fallback()
        raise SystemExit(f"Roboflow 下载失败: {last_err}")

    if not hasattr(dataset, "location") or not dataset.location:
        raise SystemExit("Roboflow 未返回 dataset.location")

    downloaded = Path(dataset.location).resolve()
    print(f"Roboflow saved to: {downloaded}")

    root = find_dataset_root(downloaded)
    if root is None:
        raise SystemExit(
            "Roboflow 下载完成但未找到 data.yaml。\n"
            f"请检查: {downloaded}\n"
            "也可在 Roboflow 网页 Export 后: scripts/import_player_dataset.py --source ..."
        )

    print(f"Dataset root detected: {root}")
    if root.resolve() != DELTA_FORCE_RAW.resolve():
        install_dataset_root(root, DELTA_FORCE_RAW)
    else:
        print("Already at target path.")

    data_yaml = DELTA_FORCE_RAW / "data.yaml"
    if not data_yaml.is_file():
        raise SystemExit(f"整理后仍未找到 data.yaml: {data_yaml}")

    print(f"OK: dataset at {DELTA_FORCE_RAW}")
    print(f"OK: {data_yaml}")


if __name__ == "__main__":
    main()
