from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from modules.pipeline.path_resolver import get_project_root, load_simple_yaml


@dataclass(frozen=True)
class YoloModelRecord:
    key: str
    name: str
    type: str
    framework: str
    task: str
    model_path: str
    resolved_model_path: str
    label_type: str
    classes: list[str]
    status: str
    description: str
    model_exists: bool


def _registry_path() -> Path:
    return get_project_root() / "configs" / "yolo_models.yaml"


def _resolve_path(path_value: str) -> Path:
    raw = Path(path_value)
    return raw if raw.is_absolute() else get_project_root() / raw


def load_model_registry() -> dict[str, YoloModelRecord]:
    raw = load_simple_yaml(_registry_path())
    models = raw.get("models", {})
    if not isinstance(models, dict):
        raise ValueError("configs/yolo_models.yaml: models must be a mapping")
    registry: dict[str, YoloModelRecord] = {}
    for key, value in models.items():
        if not isinstance(value, dict):
            continue
        model_path = str(value.get("model_path", ""))
        resolved = _resolve_path(model_path)
        exists = resolved.is_file()
        status = str(value.get("status", "unknown"))
        if not exists:
            status = "missing"
        classes_value = value.get("classes", [])
        classes = [str(item) for item in classes_value] if isinstance(classes_value, list) else []
        registry[key] = YoloModelRecord(
            key=key,
            name=str(value.get("name", key)),
            type=str(value.get("type", "unknown")),
            framework=str(value.get("framework", "unknown")),
            task=str(value.get("task", "unknown")),
            model_path=model_path,
            resolved_model_path=str(resolved),
            label_type=str(value.get("label_type", "unknown")),
            classes=classes,
            status=status,
            description=str(value.get("description", "")),
            model_exists=exists,
        )
    return registry


def get_model(model_key: str) -> YoloModelRecord:
    registry = load_model_registry()
    if model_key not in registry:
        raise KeyError(f"Unknown model_key: {model_key}")
    return registry[model_key]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect YOLO model registry.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list", help="List registered models.")
    show_parser = subparsers.add_parser("show", help="Show one registered model.")
    show_parser.add_argument("--model-key", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    registry = load_model_registry()
    if args.command == "list":
        payload = [asdict(item) for item in registry.values()]
    elif args.command == "show":
        payload = asdict(get_model(args.model_key))
    else:
        raise SystemExit(f"Unsupported command: {args.command}")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
