from __future__ import annotations

import argparse
import hashlib
from datetime import datetime
from pathlib import Path

from modules.pipeline.path_resolver import get_project_root

from .model_registry import get_model, load_model_registry


VALID_SUFFIXES = {".pt", ".onnx"}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Register a concrete YOLO model asset path.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    register_parser = subparsers.add_parser("register", help="Register a model path in configs/yolo_models.yaml.")
    register_parser.add_argument("--model-key", required=True)
    register_parser.add_argument("--model-path", required=True)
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


def relative_model_path(path: Path) -> str:
    try:
        return str(path.relative_to(get_project_root()))
    except ValueError:
        return str(path)


def update_model_path(model_key: str, model_path_value: str) -> None:
    config_path = get_project_root() / "configs" / "yolo_models.yaml"
    lines = config_path.read_text(encoding="utf-8").splitlines()
    inside_target = False
    target_indent = -1
    replaced = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped == f"{model_key}:":
            inside_target = True
            target_indent = len(line) - len(line.lstrip(" "))
            continue
        if inside_target:
            current_indent = len(line) - len(line.lstrip(" "))
            if stripped and current_indent <= (target_indent or 0):
                inside_target = False
                continue
            if stripped.startswith("model_path:"):
                prefix = " " * current_indent + "model_path: "
                lines[index] = prefix + model_path_value
                replaced = True
                inside_target = False
                continue
    if not replaced:
        raise RuntimeError(f"Could not update model_path for {model_key} in {config_path}")
    config_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def append_doc_registration(model_key: str, model_path: str, sha256: str) -> None:
    doc_path = get_project_root() / "docs" / "yolo_model_assets.md"
    existing = doc_path.read_text(encoding="utf-8") if doc_path.exists() else ""
    entry = (
        "\n## Registration Log\n\n"
        f"- `{datetime.now().isoformat()}` registered `{model_key}` -> `{model_path}`\n"
        f"- sha256: `{sha256}`\n"
    )
    if "## Registration Log" in existing:
        doc_path.write_text(existing + f"\n- `{datetime.now().isoformat()}` registered `{model_key}` -> `{model_path}`\n- sha256: `{sha256}`\n", encoding="utf-8")
    else:
        doc_path.write_text(existing.rstrip() + entry + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "register":
        raise SystemExit(f"Unsupported command: {args.command}")
    registry = load_model_registry()
    if args.model_key not in registry:
        raise SystemExit(f"Unknown model_key: {args.model_key}")
    model_path = resolve_cli_path(args.model_path)
    if not model_path.is_file():
        raise SystemExit(f"Model path not found: {model_path}")
    if model_path.suffix.lower() not in VALID_SUFFIXES:
        raise SystemExit(f"Unsupported model extension: {model_path.suffix}")
    sha256 = sha256_file(model_path)
    model_path_value = relative_model_path(model_path)
    update_model_path(args.model_key, model_path_value)
    append_doc_registration(args.model_key, model_path_value, sha256)
    print(
        f"Registered {args.model_key} -> {model_path_value}\n"
        f"sha256={sha256}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
