from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from modules.pipeline.path_resolver import ensure_dir, get_project_root
from modules.pipeline.run_manager import RunContext, create_run

from .legacy_adapter import (
    LegacyRunResult,
    append_log,
    copy_file_if_exists,
    copy_tree_if_exists,
    run_legacy_analyze_video,
)
from .model_registry import YoloModelRecord, get_model
from .task_registry import YoloTaskRecord, get_task
from .yolo_config import load_yolo_config


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run YOLO analysis through the new pipeline runtime core.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run YOLO analysis for one input video.")
    run_parser.add_argument("--project", required=True)
    run_parser.add_argument("--episode", required=True)
    run_parser.add_argument("--input-video", required=True)
    run_parser.add_argument("--model", default=None)
    run_parser.add_argument("--task-key", default=None)
    run_parser.add_argument("--workflow", default="yolo_analysis")
    run_parser.add_argument("--task", default="yolo_eval")
    run_parser.add_argument("--conf", type=float, default=None)
    run_parser.add_argument("--iou", type=float, default=None)
    run_parser.add_argument("--imgsz", type=int, default=None)
    run_parser.add_argument("--device", default=None)
    run_parser.add_argument("--sample-rate", type=int, default=None)
    run_parser.add_argument("--tracking", action="store_true")
    run_parser.add_argument("--tracker", default=None)
    return parser.parse_args(argv)


def resolve_cli_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else get_project_root() / path


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def update_inputs(run_dir: Path, payload: dict) -> None:
    write_json(run_dir / "inputs.json", payload)


def update_outputs(run_dir: Path, payload: dict) -> None:
    write_json(run_dir / "outputs.json", payload)


def update_manifest(run_dir: Path, updater) -> dict:
    manifest_path = run_dir / "manifest.json"
    manifest = load_json(manifest_path)
    manifest = updater(manifest)
    write_json(manifest_path, manifest)
    return manifest


def build_runtime_paths(context: RunContext, output_prefix: str) -> dict[str, Path]:
    yolo_dir = ensure_dir(context.run_dir / "artifacts" / "yolo")
    reports_dir = ensure_dir(context.run_dir / "reports")
    work_dir = ensure_dir(context.run_dir / "work")
    return {
        "yolo_dir": yolo_dir,
        "reports_dir": reports_dir,
        "work_dir": work_dir,
        "preview_detect": yolo_dir / f"{output_prefix}_preview.mp4",
        "detections": yolo_dir / f"{output_prefix}_detections.json",
        "best_config": yolo_dir / f"{output_prefix}_best_config.json",
        "extracted_frames": yolo_dir / "extracted_frames",
        "report_md": reports_dir / "yolo_report.md",
    }


def write_best_config(
    path: Path,
    *,
    model_key: str | None,
    task_key: str | None,
    model: Path,
    conf: float,
    iou: float,
    imgsz: int,
    tracker: str,
    device: str,
    tracking: bool,
    sample_rate: int,
) -> None:
    payload = {
        "task_key": task_key,
        "model_key": model_key,
        "model": str(model),
        "conf": conf,
        "iou": iou,
        "imgsz": imgsz,
        "tracker": tracker,
        "device": device,
        "tracking": tracking,
        "sample_rate": sample_rate,
        "generated_at": datetime.now().isoformat(),
    }
    write_json(path, payload)


def gather_output_entries(paths: dict[str, Path]) -> dict:
    return {
        "preview_detect": str(paths["preview_detect"]),
        "detections": str(paths["detections"]),
        "best_config": str(paths["best_config"]),
        "extracted_frames": str(paths["extracted_frames"]),
    }


def write_yolo_report(
    path: Path,
    *,
    context: RunContext,
    task_key: str | None,
    task_type: str,
    model_key: str | None,
    model_path: Path,
    model_exists: bool,
    input_video: Path,
    conf: float,
    iou: float,
    imgsz: int,
    tracker: str,
    tracking: bool,
    sample_rate: int,
    outputs: dict,
    legacy_result: LegacyRunResult | None,
    success: bool,
    failure_reason: str | None,
) -> None:
    lines = [
        "# YOLO Report",
        "",
        f"- run_id: `{context.run_id}`",
        f"- project: `{context.project}`",
        f"- episode: `{context.episode}`",
        f"- task_key: `{task_key or 'manual'}`",
        f"- task_type: `{task_type}`",
        f"- model_key: `{model_key or 'manual'}`",
        f"- model_path: `{model_path}`",
        f"- model_exists: `{'yes' if model_exists else 'no'}`",
        f"- input_video: `{input_video}`",
        f"- conf: `{conf}`",
        f"- iou: `{iou}`",
        f"- imgsz: `{imgsz}`",
        f"- tracker: `{tracker}`",
        f"- sample_rate: `{sample_rate}`",
        f"- tracking: `{'enabled' if tracking else 'disabled'}`",
        "",
        "## Output Files",
        "",
    ]
    for key, value in outputs.items():
        lines.append(f"- `{key}`: `{value}`")
    lines.extend(["", "## Legacy Script Call", ""])
    if legacy_result is None:
        lines.append("- legacy call: not started")
    else:
        lines.append(f"- legacy command: `{' '.join(legacy_result.command)}`")
        lines.append(f"- legacy output path: `{legacy_result.legacy_output_path}`")
        lines.append(f"- legacy report path: `{legacy_result.legacy_report_path}`")
        lines.append(f"- legacy frames dir: `{legacy_result.legacy_frames_dir}`")
        lines.append(f"- legacy return code: `{legacy_result.returncode}`")
    lines.extend(["", "## Result", ""])
    lines.append(f"- success: `{'yes' if success else 'no'}`")
    if failure_reason:
        lines.append(f"- failure_reason: {failure_reason}")
    if not model_exists:
        lines.append(f"- next_action: Provide model file at `{model_path}` or update `configs/yolo_models.yaml`.")
    elif task_type == "track_video":
        lines.append("- next_action: Add tracking-capable legacy adapter before using this task for production runs.")
    else:
        lines.append("- next_action: Review artifacts/yolo and only downstream from the standardized run directory.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def resolve_task_and_model(args: argparse.Namespace) -> tuple[str | None, str, str | None, Path, bool, float, float, int, str, int, str]:
    config = load_yolo_config()
    if args.task_key:
        task = get_task(args.task_key)
        if not task.model_registered:
            raise SystemExit(f"Task references unknown model_key: {task.model_key}")
        model_record = get_model(task.model_key)
        task_type = task.task_type
        model_key = task.model_key
        model_path = Path(model_record.resolved_model_path)
        model_exists = model_record.model_exists
        conf = args.conf if args.conf is not None else task.conf
        iou = args.iou if args.iou is not None else task.iou
        imgsz = args.imgsz if args.imgsz is not None else task.imgsz
        sample_rate = args.sample_rate if args.sample_rate is not None else task.sample_rate
        tracker = args.tracker or task.tracker
        output_prefix = task.output_prefix
        return args.task_key, task_type, model_key, model_path, model_exists, conf, iou, imgsz, tracker, sample_rate, output_prefix

    if not args.model:
        raise SystemExit("Either --task-key or --model is required.")
    model_path = resolve_cli_path(args.model)
    conf = args.conf if args.conf is not None else config.default_conf
    iou = args.iou if args.iou is not None else config.default_iou
    imgsz = args.imgsz if args.imgsz is not None else config.default_imgsz
    sample_rate = args.sample_rate if args.sample_rate is not None else config.default_sample_rate
    tracker = args.tracker or "none"
    return None, "predict_video", None, model_path, model_path.is_file(), conf, iou, imgsz, tracker, sample_rate, "manual"


def run_pipeline(args: argparse.Namespace) -> int:
    input_video = resolve_cli_path(args.input_video)
    if not input_video.is_file():
        raise SystemExit(f"Input video not found: {input_video}")

    task_key, task_type, model_key, model, model_exists, conf, iou, imgsz, tracker, sample_rate, output_prefix = resolve_task_and_model(args)
    tracking = bool(args.tracking or (task_key is not None and tracker != "none"))
    task_name_for_run = task_key or args.task
    pipeline_config = load_yolo_config()
    context = create_run(
        project=args.project,
        episode=args.episode,
        workflow=args.workflow,
        task=task_name_for_run,
    )
    paths = build_runtime_paths(context, output_prefix)
    log_path = context.run_dir / "log.txt"
    append_log(log_path, f"yolo_runner started for run_id={context.run_id}")

    inputs_payload = {
        "project": args.project,
        "episode": args.episode,
        "workflow": args.workflow,
        "task": task_name_for_run,
        "task_key": task_key,
        "task_type": task_type,
        "model_key": model_key,
        "input_video": str(input_video),
        "model": str(model),
        "model_exists": model_exists,
        "conf": conf,
        "iou": iou,
        "imgsz": imgsz,
        "device": args.device or pipeline_config.default_device,
        "tracking": tracking,
        "tracker": tracker,
        "sample_rate": sample_rate,
    }
    update_inputs(context.run_dir, inputs_payload)
    update_manifest(
        context.run_dir,
        lambda manifest: {
            **manifest,
            "inputs": inputs_payload,
            "status": "running",
        },
    )

    legacy_output_dir = ensure_dir(paths["work_dir"] / "legacy_output")
    legacy_preview = legacy_output_dir / "annotated.mp4"
    legacy_report = legacy_output_dir / "report.json"
    legacy_frames = legacy_output_dir / "frames"
    legacy_result: LegacyRunResult | None = None
    success = False
    failure_reason: str | None = None

    if not model_exists:
        failure_reason = f"model missing: expected path {model}"
        append_log(log_path, failure_reason)
    elif task_type != "predict_video":
        failure_reason = f"task_type not yet supported by legacy adapter: {task_type}"
        append_log(log_path, failure_reason)
    else:
        try:
            legacy_result = run_legacy_analyze_video(
                input_video=input_video,
                model=model,
                output_video=legacy_preview,
                report_path=legacy_report,
                frames_dir=legacy_frames,
                conf=conf,
                device=args.device or pipeline_config.default_device,
                sample_rate=sample_rate,
                log_path=log_path,
            )
            if legacy_result.returncode != 0:
                failure_reason = legacy_result.stderr.strip() or legacy_result.stdout.strip() or "legacy analyze_video failed"
                raise RuntimeError(failure_reason)

            copied_preview = copy_file_if_exists(legacy_preview, paths["preview_detect"])
            copied_report = copy_file_if_exists(legacy_report, paths["detections"])
            copied_frames = copy_tree_if_exists(legacy_frames, paths["extracted_frames"])
            write_best_config(
                paths["best_config"],
                task_key=task_key,
                model_key=model_key,
                model=model,
                conf=conf,
                iou=iou,
                imgsz=imgsz,
                tracker=tracker,
                device=args.device or pipeline_config.default_device,
                tracking=tracking,
                sample_rate=sample_rate,
            )
            if not copied_preview:
                failure_reason = f"legacy preview not found: {legacy_preview}"
                raise RuntimeError(failure_reason)
            if not copied_report:
                failure_reason = f"legacy report not found: {legacy_report}"
                raise RuntimeError(failure_reason)
            append_log(log_path, f"copied preview to {paths['preview_detect']}")
            append_log(log_path, f"copied detections to {paths['detections']}")
            append_log(log_path, f"copied extracted_frames={copied_frames} from {legacy_frames}")
            success = True
        except Exception as exc:
            if failure_reason is None:
                failure_reason = str(exc)
            append_log(log_path, f"runner failure: {failure_reason}")

    outputs_payload = gather_output_entries(paths)
    outputs_payload["legacy_output_path"] = str(legacy_output_dir)
    outputs_payload["legacy_report_path"] = str(legacy_report)
    outputs_payload["legacy_frames_dir"] = str(legacy_frames)

    update_outputs(context.run_dir, outputs_payload)
    report_artifact = str(paths["report_md"])
    manifest = update_manifest(
        context.run_dir,
        lambda manifest: {
            **manifest,
            "status": "success" if success else "failed",
            "failure_reason": failure_reason,
            "outputs": outputs_payload,
            "artifacts": [
                str(paths["preview_detect"]),
                str(paths["detections"]),
                str(paths["extracted_frames"]),
                str(paths["best_config"]),
            ],
            "reports": [report_artifact],
            "legacy_output_path": str(legacy_output_dir),
        },
    )

    write_yolo_report(
        paths["report_md"],
        context=context,
        task_key=task_key,
        task_type=task_type,
        model_key=model_key,
        model_path=model,
        model_exists=model_exists,
        input_video=input_video,
        conf=conf,
        iou=iou,
        imgsz=imgsz,
        tracker=tracker,
        tracking=tracking,
        sample_rate=sample_rate,
        outputs=outputs_payload,
        legacy_result=legacy_result,
        success=success,
        failure_reason=failure_reason,
    )
    append_log(log_path, f"manifest updated: status={manifest.get('status')}")
    append_log(log_path, f"yolo report written: {paths['report_md']}")
    print(json.dumps({"run_id": context.run_id, "run_dir": str(context.run_dir), "status": manifest.get("status")}, ensure_ascii=False, indent=2))
    return 0 if success else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "run":
        raise SystemExit(f"Unsupported command: {args.command}")
    return run_pipeline(args)


if __name__ == "__main__":
    raise SystemExit(main())
