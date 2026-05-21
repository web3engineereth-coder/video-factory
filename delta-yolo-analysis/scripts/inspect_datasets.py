#!/usr/bin/env python3
"""Inspect all datasets under datasets_raw/ and write reports."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

from dataset_paths import DATASETS_RAW, OUTPUT, PROJECT_ROOT


def count_images(images_dir: Path) -> int:
    if not images_dir.is_dir():
        return 0
    exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    return sum(1 for p in images_dir.iterdir() if p.suffix.lower() in exts)


def count_labels(labels_dir: Path) -> int:
    if not labels_dir.is_dir():
        return 0
    return sum(1 for p in labels_dir.iterdir() if p.suffix == ".txt")


def inspect_label_file(path: Path, num_classes: int) -> dict:
    empty = True
    oob = []
    class_ids: set[int] = set()
    lines_read = 0
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return {"empty": True, "oob": [], "class_ids": []}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        lines_read += 1
        empty = False
        parts = line.split()
        if not parts:
            continue
        try:
            cid = int(float(parts[0]))
        except ValueError:
            continue
        class_ids.add(cid)
        if cid < 0 or cid >= num_classes:
            oob.append(cid)
    return {"empty": empty, "oob": oob, "class_ids": sorted(class_ids), "lines": lines_read}


def parse_names(data: dict) -> dict[int, str]:
    names = data.get("names") or {}
    out: dict[int, str] = {}
    if isinstance(names, dict):
        for k, v in names.items():
            out[int(k)] = str(v)
    elif isinstance(names, list):
        for i, v in enumerate(names):
            out[i] = str(v)
    return out


def inspect_dataset(root: Path) -> dict:
    data_yaml = root / "data.yaml"
    info: dict = {
        "path": str(root),
        "has_data_yaml": data_yaml.is_file(),
        "splits": {},
        "classes": [],
        "num_classes": 0,
        "issues": [],
    }
    if not data_yaml.is_file():
        info["issues"].append("missing data.yaml")
        return info

    with open(data_yaml, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    names = parse_names(data)
    info["classes"] = [{"id": k, "name": v} for k, v in sorted(names.items())]
    info["num_classes"] = len(names) if names else int(data.get("nc", 0) or 0)
    nc = info["num_classes"] or 1

    for split in ("train", "valid", "val", "test"):
        images_rel = data.get(split) or data.get("val" if split == "valid" else split)
        if not images_rel:
            if split == "valid" and (root / "valid").is_dir():
                images_rel = "valid/images"
            continue
        images_dir = root / str(images_rel)
        if images_dir.name == "images":
            labels_dir = images_dir.parent / "labels"
        else:
            labels_dir = images_dir.parent / "labels"
            if not labels_dir.is_dir():
                labels_dir = root / str(images_rel).replace("images", "labels")

        img_n = count_images(images_dir)
        lbl_n = count_labels(labels_dir)
        empty_labels = 0
        oob_files = 0
        if labels_dir.is_dir():
            for lbl in labels_dir.glob("*.txt"):
                meta = inspect_label_file(lbl, nc)
                if meta["empty"]:
                    empty_labels += 1
                if meta["oob"]:
                    oob_files += 1

        key = "valid" if split == "val" else split
        if key in info["splits"]:
            continue
        info["splits"][key] = {
            "images_dir": str(images_dir),
            "labels_dir": str(labels_dir),
            "images": img_n,
            "labels": lbl_n,
            "empty_label_files": empty_labels,
            "oob_label_files": oob_files,
        }
        if img_n != lbl_n:
            info["issues"].append(f"{key}: image count ({img_n}) != label count ({lbl_n})")

    return info


def to_markdown(report: dict) -> str:
    lines = [
        "# Dataset inspect report",
        "",
        f"Generated: {report['generated_at']}",
        "",
        f"Root: `{report['datasets_raw']}`",
        "",
    ]
    for ds in report["datasets"]:
        lines.append(f"## {ds['name']}")
        lines.append("")
        lines.append(f"- Path: `{ds['path']}`")
        lines.append(f"- data.yaml: {'yes' if ds['has_data_yaml'] else '**missing**'}")
        lines.append(f"- Classes ({ds['num_classes']}):")
        for c in ds["classes"]:
            lines.append(f"  - `{c['id']}`: {c['name']}")
        lines.append("")
        lines.append("| Split | Images | Labels | Empty labels | OOB labels |")
        lines.append("|-------|--------|--------|--------------|------------|")
        for split, s in ds.get("splits", {}).items():
            lines.append(
                f"| {split} | {s['images']} | {s['labels']} | {s['empty_label_files']} | {s['oob_label_files']} |"
            )
        if ds.get("issues"):
            lines.append("")
            lines.append("**Issues:**")
            for issue in ds["issues"]:
                lines.append(f"- {issue}")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    datasets: list[dict] = []

    if not DATASETS_RAW.is_dir():
        DATASETS_RAW.mkdir(parents=True, exist_ok=True)

    for path in sorted(DATASETS_RAW.iterdir()):
        if not path.is_dir():
            continue
        item = inspect_dataset(path)
        item["name"] = path.name
        datasets.append(item)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "datasets_raw": str(DATASETS_RAW),
        "datasets": datasets,
    }

    md_path = OUTPUT / "dataset_inspect_report.md"
    json_path = OUTPUT / "dataset_inspect_report.json"
    md_path.write_text(to_markdown(report), encoding="utf-8")
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"OK: {md_path}")
    print(f"OK: {json_path}")
    for ds in datasets:
        print(f"  - {ds['name']}: classes={[c['name'] for c in ds['classes']]}")


if __name__ == "__main__":
    main()
