from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from modules.pipeline.path_resolver import get_project_root, load_simple_yaml

from .model_registry import load_model_registry


@dataclass(frozen=True)
class YoloTaskRecord:
    key: str
    task_type: str
    model_key: str
    model_exists: bool
    model_registered: bool
    conf: float
    iou: float
    imgsz: int
    tracker: str
    sample_rate: int
    output_prefix: str


def _registry_path() -> Path:
    return get_project_root() / "configs" / "yolo_tasks.yaml"


def load_task_registry() -> dict[str, YoloTaskRecord]:
    raw = load_simple_yaml(_registry_path())
    tasks = raw.get("tasks", {})
    if not isinstance(tasks, dict):
        raise ValueError("configs/yolo_tasks.yaml: tasks must be a mapping")
    models = load_model_registry()
    registry: dict[str, YoloTaskRecord] = {}
    for key, value in tasks.items():
        if not isinstance(value, dict):
            continue
        model_key = str(value.get("model_key", ""))
        model = models.get(model_key)
        registry[key] = YoloTaskRecord(
            key=key,
            task_type=str(value.get("task_type", "unknown")),
            model_key=model_key,
            model_exists=bool(model.model_exists) if model else False,
            model_registered=model is not None,
            conf=float(value.get("conf", 0.35)),
            iou=float(value.get("iou", 0.45)),
            imgsz=int(value.get("imgsz", 1280)),
            tracker=str(value.get("tracker", "none")),
            sample_rate=int(value.get("sample_rate", 1)),
            output_prefix=str(value.get("output_prefix", key)),
        )
    return registry


def get_task(task_key: str) -> YoloTaskRecord:
    registry = load_task_registry()
    if task_key not in registry:
        raise KeyError(f"Unknown task_key: {task_key}")
    return registry[task_key]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect YOLO task registry.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list", help="List registered tasks.")
    show_parser = subparsers.add_parser("show", help="Show one registered task.")
    show_parser.add_argument("--task-key", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    registry = load_task_registry()
    if args.command == "list":
        payload = [asdict(item) for item in registry.values()]
    elif args.command == "show":
        payload = asdict(get_task(args.task_key))
    else:
        raise SystemExit(f"Unsupported command: {args.command}")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
