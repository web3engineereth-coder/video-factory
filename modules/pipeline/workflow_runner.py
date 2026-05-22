from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from modules.yolo_lab.task_registry import get_task

from .path_resolver import ensure_dir, get_project_root, get_storage_runs_dir
from .run_manager import RunContext, create_run
from .workflow_config import WorkflowBundle, load_workflow_bundle
from .workflow_report import build_workflow_report
from .workflow_state import (
    initialize_child_runs,
    initialize_workflow_state,
    mark_step_result,
    mark_step_running,
    read_json,
    set_workflow_status,
    update_child_runs,
    write_json,
)


def normalize_path_text(value: str) -> str:
    if not value:
        return ""
    return str(Path(value).resolve(strict=False))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run and resume standardized workflows.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run one workflow.")
    run_parser.add_argument("--project", required=True)
    run_parser.add_argument("--episode", required=True)
    run_parser.add_argument("--workflow", required=True)
    run_parser.add_argument("--reuse-existing", action="store_true")

    resume_parser = subparsers.add_parser("resume", help="Resume one existing workflow run.")
    resume_parser.add_argument("--workflow-run-id", required=True)
    resume_parser.add_argument("--new-run", action="store_true")
    return parser.parse_args(argv)


def append_log(log_path: Path, message: str) -> None:
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")


def run_command(cmd: list[str], cwd: Path, log_path: Path) -> dict:
    append_log(log_path, f"exec: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if result.stdout.strip():
        append_log(log_path, f"stdout:\n{result.stdout.rstrip()}")
    if result.stderr.strip():
        append_log(log_path, f"stderr:\n{result.stderr.rstrip()}")
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or f"command failed: {' '.join(cmd)}")
    return json.loads(result.stdout)


def workflow_report_path(run_dir: Path) -> Path:
    return run_dir / "reports" / "workflow_report.md"


def child_runs_path(run_dir: Path) -> Path:
    return run_dir / "child_runs.json"


def workflow_state_path(run_dir: Path) -> Path:
    return run_dir / "workflow_state.json"


def expected_output_keys_for_step(step: dict[str, Any]) -> list[str]:
    step_type = str(step.get("type", ""))
    if step_type == "yolo_task":
        return ["preview_detect", "detections", "best_config", "extracted_frames"]
    if step_type == "yolo_compare":
        return ["vertical_stack_compare", "compare_summary", "selected_evidence_frames"]
    if step_type == "tts_task":
        return ["voiceover_wav", "voiceover_txt", "tts_manifest", "tts_check_report"]
    if step_type == "subtitle_task":
        return ["subtitles_srt", "subtitles_ass", "subtitle_manifest", "subtitle_check_report"]
    if step_type == "edit_task":
        mode = str(step.get("mode", "preview_no_tts"))
        if mode == "final_with_voice":
            return ["final_draft_mp4", "timeline_json", "edit_manifest", "edit_report"]
        return ["edit_preview_mp4", "timeline_json", "edit_manifest", "edit_report"]
    if step_type == "publish_task":
        mode = str(step.get("mode", "export_preview"))
        if mode == "export_final":
            return ["final_hardsub_mp4", "export_manifest", "publish_report"]
        return ["export_manifest", "publish_report"]
    return []


def validate_output_map(outputs: dict[str, Any], expected_keys: list[str]) -> list[str]:
    missing: list[str] = []
    for key in expected_keys:
        value = outputs.get(key)
        if not value:
            missing.append(f"{key}: output key missing")
            continue
        path = Path(str(value))
        if not path.exists():
            missing.append(f"{key}: path missing -> {path}")
    return missing


def list_candidate_runs() -> list[Path]:
    runs_dir = get_storage_runs_dir()
    return sorted([path for path in runs_dir.iterdir() if path.is_dir()], key=lambda item: item.name, reverse=True)


def read_run_payload(run_dir: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    manifest = read_json(run_dir / "manifest.json", {})
    inputs = read_json(run_dir / "inputs.json", {})
    outputs = read_json(run_dir / "outputs.json", {})
    return manifest, inputs, outputs


def find_reusable_yolo_run(project: str, episode: str, task_key: str, input_video: str) -> dict[str, Any] | None:
    task = get_task(task_key)
    expected_keys = expected_output_keys_for_step({"type": "yolo_task"})
    wanted_input_video = normalize_path_text(input_video)
    for run_dir in list_candidate_runs():
        manifest, inputs, outputs = read_run_payload(run_dir)
        if manifest.get("status") != "success":
            continue
        if manifest.get("project") != project or manifest.get("episode") != episode:
            continue
        if inputs.get("task_key") != task_key:
            continue
        if normalize_path_text(str(inputs.get("input_video", ""))) != wanted_input_video:
            continue
        if inputs.get("model_key") != task.model_key:
            continue
        if validate_output_map(outputs, expected_keys):
            continue
        return {
            "run_id": manifest.get("run_id", ""),
            "run_dir": str(run_dir),
            "type": "yolo_task",
            "status": "success",
            "outputs": outputs,
            "reused": True,
        }
    return None


def find_reusable_compare_run(
    project: str,
    episode: str,
    left_run_id: str,
    right_run_id: str,
    layout: str,
    left_label: str,
    right_label: str,
) -> dict[str, Any] | None:
    expected_keys = expected_output_keys_for_step({"type": "yolo_compare"})
    current_left_manifest, current_left_inputs, _ = read_run_payload(get_storage_runs_dir() / left_run_id)
    current_right_manifest, current_right_inputs, _ = read_run_payload(get_storage_runs_dir() / right_run_id)

    current_signature = {
        "left_task_key": str(current_left_inputs.get("task_key", current_left_manifest.get("task", ""))),
        "right_task_key": str(current_right_inputs.get("task_key", current_right_manifest.get("task", ""))),
        "left_model_key": str(current_left_inputs.get("model_key", "")),
        "right_model_key": str(current_right_inputs.get("model_key", "")),
        "left_input_video": normalize_path_text(str(current_left_inputs.get("input_video", ""))),
        "right_input_video": normalize_path_text(str(current_right_inputs.get("input_video", ""))),
    }
    for run_dir in list_candidate_runs():
        manifest, inputs, outputs = read_run_payload(run_dir)
        if manifest.get("status") != "success":
            continue
        if manifest.get("project") != project or manifest.get("episode") != episode:
            continue
        if inputs.get("layout") != layout:
            continue
        if inputs.get("left_label") != left_label or inputs.get("right_label") != right_label:
            continue
        candidate_left_run_id = str(inputs.get("left_run", ""))
        candidate_right_run_id = str(inputs.get("right_run", ""))
        if not candidate_left_run_id or not candidate_right_run_id:
            continue
        if candidate_left_run_id == left_run_id and candidate_right_run_id == right_run_id:
            signatures_match = True
        else:
            candidate_left_manifest, candidate_left_inputs, _ = read_run_payload(get_storage_runs_dir() / candidate_left_run_id)
            candidate_right_manifest, candidate_right_inputs, _ = read_run_payload(get_storage_runs_dir() / candidate_right_run_id)
            candidate_signature = {
                "left_task_key": str(candidate_left_inputs.get("task_key", candidate_left_manifest.get("task", ""))),
                "right_task_key": str(candidate_right_inputs.get("task_key", candidate_right_manifest.get("task", ""))),
                "left_model_key": str(candidate_left_inputs.get("model_key", "")),
                "right_model_key": str(candidate_right_inputs.get("model_key", "")),
                "left_input_video": normalize_path_text(str(candidate_left_inputs.get("input_video", ""))),
                "right_input_video": normalize_path_text(str(candidate_right_inputs.get("input_video", ""))),
            }
            signatures_match = candidate_signature == current_signature
        if not signatures_match:
            continue
        if validate_output_map(outputs, expected_keys):
            continue
        return {
            "run_id": manifest.get("run_id", ""),
            "run_dir": str(run_dir),
            "type": "yolo_compare",
            "status": "success",
            "outputs": outputs,
            "reused": True,
        }
    return None


def collect_workflow_outputs(children: dict[str, Any]) -> dict[str, str]:
    outputs = {
        "baseline_yolo_run": "",
        "baseline_preview": "",
        "player_v1_yolo_run": "",
        "player_v1_preview": "",
        "compare_run": "",
        "vertical_stack_compare": "",
        "compare_summary": "",
        "selected_evidence_frames": "",
        "workflow_report": "",
    }
    baseline = children.get("pretrained_coco_eval", {})
    if baseline:
        outputs["baseline_yolo_run"] = baseline.get("run_id", "")
        outputs["baseline_preview"] = str(baseline.get("outputs", {}).get("preview_detect", ""))
    player = children.get("player_v1_eval", {})
    if player:
        outputs["player_v1_yolo_run"] = player.get("run_id", "")
        outputs["player_v1_preview"] = str(player.get("outputs", {}).get("preview_detect", ""))
    compare = children.get("compare_vertical", {})
    if compare:
        compare_outputs = compare.get("outputs", {})
        outputs["compare_run"] = compare.get("run_id", "")
        outputs["vertical_stack_compare"] = str(compare_outputs.get("vertical_stack_compare", ""))
        outputs["compare_summary"] = str(compare_outputs.get("compare_summary", ""))
        outputs["selected_evidence_frames"] = str(compare_outputs.get("selected_evidence_frames", ""))
    return outputs


def update_workflow_manifest(run_dir: Path, *, status: str, inputs: dict[str, Any], outputs: dict[str, Any], report_path: Path, missing_outputs: list[str]) -> None:
    manifest = read_json(run_dir / "manifest.json", {})
    manifest["status"] = status
    manifest["inputs"] = inputs
    manifest["outputs"] = outputs
    manifest["reports"] = [str(report_path)]
    manifest["artifacts"] = [
        outputs.get("baseline_preview", ""),
        outputs.get("player_v1_preview", ""),
        outputs.get("vertical_stack_compare", ""),
        outputs.get("compare_summary", ""),
        outputs.get("selected_evidence_frames", ""),
    ]
    manifest["failure_reason"] = "; ".join(missing_outputs) if missing_outputs else None
    write_json(run_dir / "manifest.json", manifest)


def step_payload_for_child(step_type: str, child: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": child.get("status", "success"),
        "child_run_id": child.get("run_id", ""),
        "reused": bool(child.get("reused", False)),
        "skipped": False,
        "error": "",
        "step_type": step_type,
        "actual_outputs": child.get("outputs", {}),
    }


def execute_yolo_step(project: str, episode: str, step: dict[str, Any], input_video: str, log_path: Path) -> dict[str, Any]:
    payload = run_command(
        [
            sys.executable,
            "-m",
            "modules.yolo_lab.yolo_runner",
            "run",
            "--project",
            project,
            "--episode",
            episode,
            "--task-key",
            str(step.get("task_key")),
            "--input-video",
            input_video,
        ],
        cwd=get_project_root(),
        log_path=log_path,
    )
    child_run_dir = Path(payload["run_dir"])
    outputs = read_json(child_run_dir / "outputs.json", {})
    return {
        "run_id": payload.get("run_id", ""),
        "run_dir": str(child_run_dir),
        "type": "yolo_task",
        "status": payload.get("status", "success"),
        "outputs": outputs,
        "reused": False,
    }


def execute_compare_step(project: str, episode: str, step: dict[str, Any], left_run_id: str, right_run_id: str, log_path: Path) -> dict[str, Any]:
    payload = run_command(
        [
            sys.executable,
            "-m",
            "modules.yolo_lab.compare_runner",
            "run",
            "--project",
            project,
            "--episode",
            episode,
            "--left-run",
            left_run_id,
            "--right-run",
            right_run_id,
            "--left-label",
            str(step.get("left_label")),
            "--right-label",
            str(step.get("right_label")),
            "--layout",
            str(step.get("layout", "vertical_stack")),
        ],
        cwd=get_project_root(),
        log_path=log_path,
    )
    child_run_dir = Path(payload["run_dir"])
    outputs = read_json(child_run_dir / "outputs.json", {})
    return {
        "run_id": payload.get("compare_run_id", ""),
        "run_dir": str(child_run_dir),
        "type": "yolo_compare",
        "status": payload.get("status", "success"),
        "outputs": outputs,
        "reused": False,
    }


def execute_publish_step(project: str, episode: str, step: dict[str, Any], log_path: Path) -> dict[str, Any]:
    mode = str(step.get("mode", "export_preview"))
    payload = run_command(
        [
            sys.executable,
            "-m",
            "modules.publish_lab.publish_runner",
            "run",
            "--project",
            project,
            "--episode",
            episode,
            "--mode",
            mode,
        ],
        cwd=get_project_root(),
        log_path=log_path,
    )
    child_run_dir = Path(payload["run_dir"])
    outputs = read_json(child_run_dir / "outputs.json", {})
    return {
        "run_id": payload.get("publish_run_id", ""),
        "run_dir": str(child_run_dir),
        "type": "publish_task",
        "status": payload.get("status", "failed"),
        "outputs": outputs,
        "reused": False,
    }


def execute_edit_step(project: str, episode: str, step: dict[str, Any], log_path: Path) -> dict[str, Any]:
    mode = str(step.get("mode", "preview_no_tts"))
    payload = run_command(
        [
            sys.executable,
            "-m",
            "modules.edit_lab.edit_runner",
            "run",
            "--project",
            project,
            "--episode",
            episode,
            "--mode",
            mode,
        ],
        cwd=get_project_root(),
        log_path=log_path,
    )
    child_run_dir = Path(payload["run_dir"])
    outputs = read_json(child_run_dir / "outputs.json", {})
    return {
        "run_id": payload.get("edit_run_id", ""),
        "run_dir": str(child_run_dir),
        "type": "edit_task",
        "status": payload.get("status", "failed"),
        "outputs": outputs,
        "reused": False,
    }


def execute_subtitle_step(project: str, episode: str, step: dict[str, Any], log_path: Path) -> dict[str, Any]:
    payload = run_command(
        [
            sys.executable,
            "-m",
            "modules.subtitle_lab.subtitle_runner",
            "run",
            "--project",
            project,
            "--episode",
            episode,
        ],
        cwd=get_project_root(),
        log_path=log_path,
    )
    child_run_dir = Path(payload["run_dir"])
    outputs = read_json(child_run_dir / "outputs.json", {})
    return {
        "run_id": payload.get("subtitle_run_id", ""),
        "run_dir": str(child_run_dir),
        "type": "subtitle_task",
        "status": payload.get("status", "failed"),
        "outputs": outputs,
        "reused": False,
    }


def execute_tts_step(project: str, episode: str, step: dict[str, Any], log_path: Path) -> dict[str, Any]:
    payload = run_command(
        [
            sys.executable,
            "-m",
            "modules.tts_lab.tts_runner",
            "run",
            "--project",
            project,
            "--episode",
            episode,
            "--script",
            str(step.get("script")),
        ],
        cwd=get_project_root(),
        log_path=log_path,
    )
    child_run_dir = Path(payload["run_dir"])
    outputs = read_json(child_run_dir / "outputs.json", {})
    return {
        "run_id": payload.get("tts_run_id", ""),
        "run_dir": str(child_run_dir),
        "type": "tts_task",
        "status": payload.get("status", "success"),
        "outputs": outputs,
        "reused": False,
    }


def seed_existing_step_state(state_path: Path, step: dict[str, Any], child: dict[str, Any]) -> None:
    expected = expected_output_keys_for_step(step)
    status = "reused" if child.get("reused") else child.get("status", "success")
    mark_step_result(
        state_path,
        step_key=str(step.get("step_key", "")),
        step_type=str(step.get("type", "")),
        status=status,
        child_run_id=str(child.get("run_id", "")),
        reused=bool(child.get("reused", False)),
        skipped=False,
        error="",
        expected_outputs=expected,
        actual_outputs=child.get("outputs", {}),
    )


def finalize_workflow_run(run_dir: Path, *, workflow_run_id: str, bundle: WorkflowBundle, inputs_payload: dict[str, Any]) -> str:
    state = read_json(workflow_state_path(run_dir), {})
    children = read_json(child_runs_path(run_dir), {})
    report_path = workflow_report_path(run_dir)
    outputs = collect_workflow_outputs(children)
    outputs["workflow_report"] = str(report_path)

    steps_for_report = []
    missing_outputs: list[str] = []
    for step_key, step_data in state.get("steps", {}).items():
        steps_for_report.append(step_data)
        if step_data.get("status") in {"success", "reused"}:
            for item in validate_output_map(step_data.get("actual_outputs", {}), list(step_data.get("expected_outputs", []))):
                missing_outputs.append(f"{step_key}: {item}")

    final_status = state.get("status", "running")
    if missing_outputs and final_status not in {"failed"}:
        final_status = "failed"
        set_workflow_status(workflow_state_path(run_dir), "failed", finished=True)
    elif final_status == "running":
        final_status = "success"
        set_workflow_status(workflow_state_path(run_dir), "success", finished=True)
    elif final_status in {"success", "failed"}:
        set_workflow_status(workflow_state_path(run_dir), final_status, finished=True)

    build_workflow_report(
        report_path,
        workflow_run_id=workflow_run_id,
        project=str(bundle.episode.get("project", "")),
        episode=str(bundle.episode.get("episode", "")),
        workflow_key=str(bundle.workflow_ref.get("workflow_key", "")),
        input_video=str(inputs_payload.get("input_video", "")),
        workflow_status=final_status,
        steps=steps_for_report,
        outputs=outputs,
        missing_outputs=missing_outputs,
        next_action=(
            "Review missing outputs and resume the workflow from the failed step."
            if final_status == "failed"
            else "Workflow outputs are stable. This run can move into the next non-export stage."
        ),
    )
    write_json(run_dir / "outputs.json", outputs)
    update_workflow_manifest(
        run_dir,
        status=final_status,
        inputs=inputs_payload,
        outputs=outputs,
        report_path=report_path,
        missing_outputs=missing_outputs,
    )
    return final_status


def run_steps(
    *,
    run_dir: Path,
    workflow_run_id: str,
    bundle: WorkflowBundle,
    inputs_payload: dict[str, Any],
    reuse_existing: bool,
    resume_mode: bool,
) -> str:
    log_path = run_dir / "log.txt"
    state_path = workflow_state_path(run_dir)
    children_path = child_runs_path(run_dir)
    current_state = read_json(state_path, {})
    current_children = read_json(children_path, {})
    project = str(bundle.episode.get("project", ""))
    episode = str(bundle.episode.get("episode", ""))
    input_video = str(inputs_payload.get("input_video", ""))

    for step in bundle.workflow_config.get("steps", []):
        if not isinstance(step, dict):
            continue
        step_key = str(step.get("step_key", ""))
        step_type = str(step.get("type", ""))
        expected = expected_output_keys_for_step(step)
        step_state = current_state.get("steps", {}).get(step_key, {})
        step_status = str(step_state.get("status", "pending"))

        if resume_mode and step_status in {"success", "reused"}:
            child = current_children.get(step_key, {})
            if child and not validate_output_map(child.get("outputs", {}), expected):
                append_log(log_path, f"resume skip successful step: {step_key}")
                continue

        mark_step_running(state_path, step_key)

        try:
            child: dict[str, Any] | None = None
            if step_type == "yolo_task":
                if reuse_existing:
                    child = find_reusable_yolo_run(project, episode, str(step.get("task_key", "")), input_video)
                if child is None:
                    child = execute_yolo_step(project, episode, step, input_video, log_path)
                else:
                    append_log(log_path, f"reused existing yolo run for {step_key}: {child['run_id']}")
            elif step_type == "yolo_compare":
                children_now = read_json(children_path, {})
                left_step = str(step.get("left_step", ""))
                right_step = str(step.get("right_step", ""))
                left_run_id = str(children_now.get(left_step, {}).get("run_id", ""))
                right_run_id = str(children_now.get(right_step, {}).get("run_id", ""))
                if not left_run_id or not right_run_id:
                    raise RuntimeError(f"compare dependencies missing: {left_step} / {right_step}")
                if reuse_existing:
                    child = find_reusable_compare_run(
                        project,
                        episode,
                        left_run_id,
                        right_run_id,
                        str(step.get("layout", "vertical_stack")),
                        str(step.get("left_label", "")),
                        str(step.get("right_label", "")),
                    )
                if child is None:
                    child = execute_compare_step(project, episode, step, left_run_id, right_run_id, log_path)
                else:
                    append_log(log_path, f"reused existing compare run for {step_key}: {child['run_id']}")
            elif step_type == "tts_task":
                child = execute_tts_step(project, episode, step, log_path)
            elif step_type == "subtitle_task":
                child = execute_subtitle_step(project, episode, step, log_path)
            elif step_type == "edit_task":
                child = execute_edit_step(project, episode, step, log_path)
            elif step_type == "publish_task":
                child = execute_publish_step(project, episode, step, log_path)
            else:
                raise RuntimeError(f"Unsupported step type: {step_type}")

            missing = validate_output_map(child.get("outputs", {}), expected)
            if missing:
                raise RuntimeError("; ".join(missing))

            update_child_runs(children_path, step_key, child)
            mark_step_result(
                state_path,
                step_key=step_key,
                step_type=step_type,
                status="reused" if child.get("reused") else "success",
                child_run_id=str(child.get("run_id", "")),
                reused=bool(child.get("reused", False)),
                skipped=False,
                error="",
                expected_outputs=expected,
                actual_outputs=child.get("outputs", {}),
            )
            current_state = read_json(state_path, {})
            current_children = read_json(children_path, {})
        except Exception as exc:
            append_log(log_path, f"workflow step failed: {step_key} -> {exc}")
            mark_step_result(
                state_path,
                step_key=step_key,
                step_type=step_type,
                status="failed",
                child_run_id="",
                reused=False,
                skipped=False,
                error=str(exc),
                expected_outputs=expected,
                actual_outputs={},
            )
            set_workflow_status(state_path, "failed", finished=True)
            return finalize_workflow_run(run_dir, workflow_run_id=workflow_run_id, bundle=bundle, inputs_payload=inputs_payload)

    set_workflow_status(state_path, "success", finished=True)
    return finalize_workflow_run(run_dir, workflow_run_id=workflow_run_id, bundle=bundle, inputs_payload=inputs_payload)


def create_workflow_context(project: str, episode: str, workflow_key: str) -> RunContext:
    workflow_task = f"workflow_{workflow_key}"
    return create_run(project=project, episode=episode, workflow="workflow_runner", task=workflow_task)


def setup_new_workflow_run(context: RunContext, bundle: WorkflowBundle) -> dict[str, Any]:
    run_dir = context.run_dir
    ensure_dir(run_dir / "reports")
    ensure_dir(run_dir / "artifacts")
    ensure_dir(run_dir / "work")
    input_video = str(bundle.assets.get("input_video", {}).get("path", ""))
    inputs_payload = {
        "project": context.project,
        "episode": context.episode,
        "workflow_key": str(bundle.workflow_ref.get("workflow_key", "")),
        "input_video": str((get_project_root() / input_video)) if not Path(input_video).is_absolute() else input_video,
        "episode_config": str(bundle.episode_path),
        "assets_config": str(bundle.assets_path),
        "workflow_config": str(bundle.workflow_config_path),
    }
    write_json(run_dir / "inputs.json", inputs_payload)
    initialize_child_runs(child_runs_path(run_dir))
    initialize_workflow_state(
        workflow_state_path(run_dir),
        workflow_run_id=context.run_id,
        workflow_key=str(bundle.workflow_ref.get("workflow_key", "")),
        project=context.project,
        episode=context.episode,
        steps=[dict(step, expected_outputs=expected_output_keys_for_step(step)) for step in bundle.workflow_config.get("steps", []) if isinstance(step, dict)],
    )
    update_workflow_manifest(
        run_dir,
        status="running",
        inputs=inputs_payload,
        outputs={},
        report_path=workflow_report_path(run_dir),
        missing_outputs=[],
    )
    return inputs_payload


def run_workflow(args: argparse.Namespace) -> int:
    bundle = load_workflow_bundle(args.project, args.episode)
    workflow_key = str(bundle.workflow_ref.get("workflow_key", ""))
    if workflow_key != args.workflow:
        raise SystemExit(f"workflow mismatch: requested={args.workflow}, episode points to {workflow_key}")
    context = create_workflow_context(args.project, args.episode, args.workflow)
    inputs_payload = setup_new_workflow_run(context, bundle)
    final_status = run_steps(
        run_dir=context.run_dir,
        workflow_run_id=context.run_id,
        bundle=bundle,
        inputs_payload=inputs_payload,
        reuse_existing=bool(args.reuse_existing),
        resume_mode=False,
    )
    print(json.dumps({"workflow_run_id": context.run_id, "run_dir": str(context.run_dir), "status": final_status}, ensure_ascii=False, indent=2))
    return 0 if final_status == "success" else 1


def load_bundle_from_existing_run(run_dir: Path) -> tuple[WorkflowBundle, dict[str, Any], str]:
    manifest = read_json(run_dir / "manifest.json", {})
    inputs_payload = read_json(run_dir / "inputs.json", {})
    project = str(manifest.get("project", ""))
    episode = str(manifest.get("episode", ""))
    bundle = load_workflow_bundle(project, episode)
    return bundle, inputs_payload, str(manifest.get("run_id", run_dir.name))


def resume_workflow(args: argparse.Namespace) -> int:
    existing_run_dir = get_storage_runs_dir() / args.workflow_run_id
    if not existing_run_dir.is_dir():
        raise SystemExit(f"workflow run not found: {existing_run_dir}")

    bundle, inputs_payload, workflow_run_id = load_bundle_from_existing_run(existing_run_dir)
    target_run_dir = existing_run_dir
    target_run_id = workflow_run_id

    if args.new_run:
        context = create_workflow_context(str(bundle.episode.get("project", "")), str(bundle.episode.get("episode", "")), str(bundle.workflow_ref.get("workflow_key", "")))
        target_run_dir = context.run_dir
        target_run_id = context.run_id
        ensure_dir(target_run_dir / "reports")
        ensure_dir(target_run_dir / "artifacts")
        ensure_dir(target_run_dir / "work")
        write_json(target_run_dir / "inputs.json", inputs_payload)
        write_json(child_runs_path(target_run_dir), read_json(child_runs_path(existing_run_dir), {}))
        write_json(workflow_state_path(target_run_dir), read_json(workflow_state_path(existing_run_dir), {}))

    final_status = run_steps(
        run_dir=target_run_dir,
        workflow_run_id=target_run_id,
        bundle=bundle,
        inputs_payload=inputs_payload,
        reuse_existing=True,
        resume_mode=True,
    )
    print(json.dumps({"workflow_run_id": target_run_id, "run_dir": str(target_run_dir), "status": final_status}, ensure_ascii=False, indent=2))
    return 0 if final_status == "success" else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "run":
        return run_workflow(args)
    if args.command == "resume":
        return resume_workflow(args)
    raise SystemExit(f"Unsupported command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
