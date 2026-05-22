from __future__ import annotations

import argparse
import csv
import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from modules.pipeline.path_resolver import ensure_dir, get_project_root

from .model_registry import load_model_registry


MODEL_SUFFIXES = {".pt", ".onnx"}
PRETRAINED_NAMES = {
    "yolov8n.pt",
    "yolov8s.pt",
    "yolov8m.pt",
    "yolo11n.pt",
    "yolo11m.pt",
}


@dataclass(frozen=True)
class ModelAssetRecord:
    path: str
    filename: str
    extension: str
    size_bytes: int
    modified_time: str
    sha256: str
    guessed_model_name: str
    guessed_role: str
    framework: str
    source_dir: str
    has_results_csv: bool
    has_args_yaml: bool
    has_opt_yaml: bool
    recommended_model_key: str
    recommended_action: str
    reason: str


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scan YOLO model assets.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan_parser = subparsers.add_parser("scan", help="Scan model roots and build an index.")
    scan_parser.add_argument("--roots", nargs="+", required=True)
    scan_parser.add_argument("--out", required=True)
    return parser.parse_args(argv)


def resolve_cli_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else get_project_root() / path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def nearest_metadata_flags(path: Path) -> tuple[bool, bool, bool]:
    search_dirs = [path.parent, path.parent.parent]
    results = any((directory / "results.csv").is_file() for directory in search_dirs if directory.exists())
    args_yaml = any((directory / "args.yaml").is_file() for directory in search_dirs if directory.exists())
    opt_yaml = any((directory / "opt.yaml").is_file() for directory in search_dirs if directory.exists())
    return results, args_yaml, opt_yaml


def guess_role(path: Path) -> tuple[str, str]:
    name = path.name.lower()
    path_text = str(path).lower()
    if name in PRETRAINED_NAMES:
        return "pretrained", "well-known pretrained checkpoint filename"
    if name == "best.pt":
        return "custom_best", "best.pt usually indicates the best training checkpoint"
    if name == "last.pt":
        return "custom_last", "last.pt usually indicates the last training checkpoint"
    if path.suffix.lower() == ".onnx":
        return "exported_onnx", "onnx export detected"
    return "unknown", "no specific model rule matched"


def guess_model_name(path: Path) -> str:
    if path.name in {"best.pt", "last.pt"}:
        return path.parent.parent.name if path.parent.parent.name else path.stem
    return path.stem


def recommend(path: Path, role: str) -> tuple[str, str, str]:
    path_text = str(path).lower()
    if "player" in path_text and role == "custom_best":
        return "player_v1_candidate", "register_candidate", "player-related best.pt candidate"
    if "delta" in path_text and role == "custom_best":
        return "player_v1_candidate", "register_candidate", "delta-related best.pt candidate"
    if "runs/detect/train" in path_text and role == "custom_best":
        return "detect_train_candidate", "manual_review", "general detect training best.pt candidate"
    if role == "pretrained":
        return "pretrained_reference", "keep_registered", "pretrained checkpoint"
    if role == "custom_last":
        return "training_resume_candidate", "do_not_register_as_primary", "last.pt is usually for resume/debug, not primary evaluation"
    if role == "exported_onnx":
        return "onnx_export_candidate", "manual_review", "exported model candidate"
    return "unknown", "manual_review", "insufficient signal for automatic recommendation"


def scan_models(roots: list[Path]) -> list[ModelAssetRecord]:
    records: list[ModelAssetRecord] = []
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in MODEL_SUFFIXES):
            stat = path.stat()
            has_results_csv, has_args_yaml, has_opt_yaml = nearest_metadata_flags(path)
            role, role_reason = guess_role(path)
            recommended_model_key, recommended_action, recommendation_reason = recommend(path, role)
            records.append(
                ModelAssetRecord(
                    path=str(path.relative_to(get_project_root())) if path.is_relative_to(get_project_root()) else str(path),
                    filename=path.name,
                    extension=path.suffix.lower(),
                    size_bytes=stat.st_size,
                    modified_time=datetime.fromtimestamp(stat.st_mtime).isoformat(),
                    sha256=sha256_file(path),
                    guessed_model_name=guess_model_name(path),
                    guessed_role=role,
                    framework="ultralytics",
                    source_dir=str(root.relative_to(get_project_root())) if root.is_relative_to(get_project_root()) else str(root),
                    has_results_csv=has_results_csv,
                    has_args_yaml=has_args_yaml,
                    has_opt_yaml=has_opt_yaml,
                    recommended_model_key=recommended_model_key,
                    recommended_action=recommended_action,
                    reason=f"{role_reason}; {recommendation_reason}",
                )
            )
    return records


def write_json(records: list[ModelAssetRecord], out_dir: Path) -> Path:
    path = out_dir / "model_index.json"
    path.write_text(json.dumps([asdict(record) for record in records], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def write_csv(records: list[ModelAssetRecord], out_dir: Path) -> Path:
    path = out_dir / "model_index.csv"
    fieldnames = list(ModelAssetRecord.__dataclass_fields__.keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            writer.writerow(asdict(record))
    return path


def _group(records: list[ModelAssetRecord], role: str) -> list[ModelAssetRecord]:
    return [record for record in records if record.guessed_role == role]


def write_markdown(records: list[ModelAssetRecord], out_dir: Path) -> Path:
    path = out_dir / "model_index.md"
    registry = load_model_registry()
    pretrained_records = _group(records, "pretrained")
    custom_best_records = _group(records, "custom_best")
    custom_last_records = _group(records, "custom_last")
    registered_lines = ["# Registered Models", ""]
    for key, model in registry.items():
        registered_lines.append(
            f"- `{key}`: status=`{model.status}`, exists=`{'yes' if model.model_exists else 'no'}`, path=`{model.model_path}`"
        )
    missing_registered = [f"- `{key}` -> expected `{model.model_path}`" for key, model in registry.items() if not model.model_exists]
    player_candidates = [
        record for record in records
        if record.recommended_model_key == "player_v1_candidate" and record.guessed_role == "custom_best"
    ]
    recommended_lines = ["# Recommended Actions", ""]
    if player_candidates:
        best_candidate = player_candidates[0]
        recommended_lines.append(f"- player_v1 推荐候选: `{best_candidate.path}`")
        recommended_lines.append(
            f"- 推荐注册命令: `python -m modules.yolo_lab.model_importer register --model-key player_v1 --model-path {best_candidate.path}`"
        )
    else:
        recommended_lines.append("- player_v1 未找到明确 best.pt 候选。")
        recommended_lines.append("- next action: 从历史训练机恢复 `best.pt`，或重新训练后再登记。")

    sections = [
        *registered_lines,
        "",
        "# Pretrained Models",
        "",
        *([f"- `{record.path}`" for record in pretrained_records] if pretrained_records else ["- (none)"]),
        "",
        "# Custom Best Candidates",
        "",
        *(
            [
                f"- `{record.path}` | results.csv={record.has_results_csv} | args.yaml={record.has_args_yaml} | reason={record.reason}"
                for record in custom_best_records
            ]
            if custom_best_records
            else ["- (none)"]
        ),
        "",
        "# Custom Last Candidates",
        "",
        *(
            [
                f"- `{record.path}` | results.csv={record.has_results_csv} | args.yaml={record.has_args_yaml} | reason={record.reason}"
                for record in custom_last_records
            ]
            if custom_last_records
            else ["- (none)"]
        ),
        "",
        "# Missing Registered Models",
        "",
        *(missing_registered or ["- (none)"]),
        "",
        *recommended_lines,
        "",
    ]
    path.write_text("\n".join(sections) + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "scan":
        raise SystemExit(f"Unsupported command: {args.command}")
    roots = [resolve_cli_path(item) for item in args.roots]
    out_dir = ensure_dir(resolve_cli_path(args.out))
    records = scan_models(roots)
    write_json(records, out_dir)
    write_csv(records, out_dir)
    write_markdown(records, out_dir)
    print(json.dumps({"count": len(records), "out_dir": str(out_dir)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
