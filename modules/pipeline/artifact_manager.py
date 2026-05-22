from __future__ import annotations

import argparse
import csv
import hashlib
import json
import mimetypes
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .path_resolver import ensure_dir, get_project_root, load_simple_yaml


@dataclass(frozen=True)
class ArtifactRecord:
    path: str
    filename: str
    extension: str
    size_bytes: int
    modified_time: str
    sha256: str
    media_type: str
    guessed_role: str
    value_level: str
    risk_level: str
    recommended_action: str
    reason: str


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scan artifacts and classify output files.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan_parser = subparsers.add_parser("scan", help="Scan a directory and build an artifact index.")
    scan_parser.add_argument("--root", required=True, help="Root directory to scan.")
    scan_parser.add_argument("--out", required=True, help="Output directory for artifact indexes.")
    return parser.parse_args(argv)


def load_artifact_rules() -> dict[str, Any]:
    config_path = get_project_root() / "configs" / "artifact_rules.yaml"
    return load_simple_yaml(config_path)


def resolve_cli_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else get_project_root() / path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def guess_media_type(path: Path) -> str:
    guess, _ = mimetypes.guess_type(path.name)
    if guess:
        return guess
    suffix = path.suffix.lower()
    if suffix in {".md", ".txt", ".json", ".yaml", ".yml", ".csv", ".srt", ".ass"}:
        return "text/plain"
    return "application/octet-stream"


def _matches_any(value: str, patterns: list[str]) -> bool:
    lowered = value.lower()
    return any(pattern.lower() in lowered for pattern in patterns)


def classify_role(path: Path, rules: dict[str, Any]) -> tuple[str, str]:
    name = path.name.lower()
    stem = path.stem.lower()
    extension = path.suffix.lower()
    role_rules = rules.get("rules", {})
    for role, spec in role_rules.items():
        if not isinstance(spec, dict):
            continue
        contains = spec.get("contains", [])
        filenames = spec.get("filenames", [])
        extensions = spec.get("extensions", [])
        starts_with = spec.get("starts_with", [])
        if isinstance(filenames, list) and name in {item.lower() for item in filenames if isinstance(item, str)}:
            return role, f"filename matched {name}"
        if isinstance(starts_with, list) and any(name.startswith(item.lower()) for item in starts_with if isinstance(item, str)):
            return role, f"filename starts with configured prefix: {name}"
        if isinstance(extensions, list) and extension in {item.lower() for item in extensions if isinstance(item, str)}:
            if contains and _matches_any(stem, [item for item in contains if isinstance(item, str)]):
                return role, f"extension {extension} and token matched"
            if not contains:
                return role, f"extension matched {extension}"
        if isinstance(contains, list) and _matches_any(name, [item for item in contains if isinstance(item, str)]):
            return role, f"token matched in filename: {name}"
    return "unknown", "no rule matched"


def role_metadata(role: str) -> tuple[str, str, str]:
    if role == "final_candidate":
        return "high", "medium", "review_for_publish"
    if role in {"subtitle", "voiceover", "source_script", "report"}:
        return "medium", "low", "keep_and_review"
    if role == "preview":
        return "medium", "low", "preview_only"
    if role == "intermediate":
        return "low", "low", "keep_for_traceability"
    if role in {"temp", "rejected"}:
        return "low", "high", "do_not_publish"
    return "unknown", "medium", "manual_review"


def scan_artifacts(root: Path) -> list[ArtifactRecord]:
    rules = load_artifact_rules()
    records: list[ArtifactRecord] = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        stat = path.stat()
        role, reason = classify_role(path, rules)
        value_level, risk_level, recommended_action = role_metadata(role)
        records.append(
            ArtifactRecord(
                path=str(path.relative_to(get_project_root())) if path.is_relative_to(get_project_root()) else str(path),
                filename=path.name,
                extension=path.suffix.lower(),
                size_bytes=stat.st_size,
                modified_time=datetime.fromtimestamp(stat.st_mtime).isoformat(),
                sha256=sha256_file(path),
                media_type=guess_media_type(path),
                guessed_role=role,
                value_level=value_level,
                risk_level=risk_level,
                recommended_action=recommended_action,
                reason=reason,
            )
        )
    return records


def write_json(records: list[ArtifactRecord], out_dir: Path) -> Path:
    out_path = out_dir / "artifact_index.json"
    payload = [asdict(record) for record in records]
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out_path


def write_csv(records: list[ArtifactRecord], out_dir: Path) -> Path:
    out_path = out_dir / "artifact_index.csv"
    fieldnames = list(asdict(records[0]).keys()) if records else list(ArtifactRecord.__dataclass_fields__.keys())
    with out_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            writer.writerow(asdict(record))
    return out_path


def write_markdown(records: list[ArtifactRecord], out_dir: Path, root: Path) -> Path:
    out_path = out_dir / "artifact_index.md"
    lines = [
        "# Artifact Index",
        "",
        f"- Scan root: `{root}`",
        f"- File count: `{len(records)}`",
        "",
        "| path | role | media_type | value | risk | action | reason |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for record in records:
        lines.append(
            f"| `{record.path}` | `{record.guessed_role}` | `{record.media_type}` | "
            f"`{record.value_level}` | `{record.risk_level}` | `{record.recommended_action}` | {record.reason} |"
        )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "scan":
        raise SystemExit(f"Unsupported command: {args.command}")
    root = resolve_cli_path(args.root)
    out_dir = ensure_dir(resolve_cli_path(args.out))
    records = scan_artifacts(root)
    write_json(records, out_dir)
    write_csv(records, out_dir)
    write_markdown(records, out_dir, root)
    print(json.dumps({"root": str(root), "out_dir": str(out_dir), "count": len(records)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
