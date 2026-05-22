from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .external_service_guard import check_service
from .path_resolver import ensure_dir, get_project_root, load_simple_yaml
from .workflow_runner import (
    expected_output_keys_for_step,
    find_reusable_compare_run,
    find_reusable_yolo_run,
)
from .workflow_step_adapter import get_adapter


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate prerequisites and plan workflow execution without running."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for cmd in ("validate", "plan"):
        p = subparsers.add_parser(cmd)
        p.add_argument("--project", required=True)
        p.add_argument("--episode", required=True)
        p.add_argument("--workflow", required=True, help="Workflow key, e.g. delta_yolo_compare")
    return parser.parse_args(argv)


def _load_workflow_config(workflow_key: str) -> tuple[Path, dict[str, Any]]:
    path = get_project_root() / "configs" / "workflows" / f"{workflow_key}.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"workflow config missing: {path}")
    return path, load_simple_yaml(path)


def _load_episode_files(project: str, episode: str) -> tuple[Path, dict[str, Any], Path, dict[str, Any]]:
    base = get_project_root() / "projects" / project / "episodes" / episode
    episode_path = base / "episode.yaml"
    assets_path = base / "assets.yaml"
    if not episode_path.is_file():
        raise FileNotFoundError(f"episode config missing: {episode_path}")
    if not assets_path.is_file():
        raise FileNotFoundError(f"assets config missing: {assets_path}")
    return episode_path, load_simple_yaml(episode_path), assets_path, load_simple_yaml(assets_path)


def _resolve_input_video(assets: dict[str, Any]) -> str:
    raw = str(assets.get("input_video", {}).get("path", ""))
    if not raw:
        return ""
    p = Path(raw)
    return str(p) if p.is_absolute() else str(get_project_root() / raw)


def _check_yolo_step(step: dict[str, Any], input_video: str) -> list[dict[str, Any]]:
    from modules.yolo_lab.task_registry import load_task_registry

    checks: list[dict[str, Any]] = []
    key = str(step.get("step_key", "?"))
    task_key = str(step.get("task_key", ""))

    try:
        registry = load_task_registry()
    except Exception as exc:
        checks.append({"name": f"step.{key}.task_registry", "status": "fail", "detail": str(exc)})
        return checks

    if task_key not in registry:
        checks.append({"name": f"step.{key}.task_key", "status": "fail", "detail": f"'{task_key}' not in yolo_tasks.yaml"})
    else:
        task = registry[task_key]
        if not task.model_registered:
            checks.append({"name": f"step.{key}.model", "status": "fail", "detail": f"model '{task.model_key}' not registered"})
        elif not task.model_exists:
            checks.append({"name": f"step.{key}.model", "status": "fail", "detail": f"model file missing: {task.model_key}"})
        else:
            checks.append({"name": f"step.{key}.model", "status": "pass", "detail": f"model '{task.model_key}' exists"})

    if not input_video:
        checks.append({"name": f"step.{key}.input_video", "status": "fail", "detail": "no input_video in assets.yaml"})
    elif not Path(input_video).is_file():
        checks.append({"name": f"step.{key}.input_video", "status": "fail", "detail": f"file missing: {input_video}"})
    else:
        checks.append({"name": f"step.{key}.input_video", "status": "pass", "detail": input_video})

    return checks


def _check_compare_step(step: dict[str, Any], all_step_keys: set[str]) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    key = str(step.get("step_key", "?"))
    for dep_attr in ("left_step", "right_step"):
        dep = str(step.get(dep_attr, ""))
        if not dep:
            checks.append({"name": f"step.{key}.{dep_attr}", "status": "fail", "detail": f"{dep_attr} not set"})
        elif dep not in all_step_keys:
            checks.append({"name": f"step.{key}.{dep_attr}", "status": "fail", "detail": f"dependency '{dep}' not found in workflow steps"})
        else:
            checks.append({"name": f"step.{key}.{dep_attr}", "status": "pass", "detail": dep})
    return checks


def _check_tts_step(step: dict[str, Any]) -> list[dict[str, Any]]:
    from modules.tts_lab.tts_config import load_tts_config

    checks: list[dict[str, Any]] = []
    key = str(step.get("step_key", "?"))
    script_val = str(step.get("script", ""))
    script_path = Path(script_val) if Path(script_val).is_absolute() else get_project_root() / script_val

    if not script_path.is_file():
        checks.append({"name": f"step.{key}.script", "status": "fail", "detail": f"missing: {script_path}"})
    else:
        text = script_path.read_text(encoding="utf-8").strip()
        if not text:
            checks.append({"name": f"step.{key}.script", "status": "fail", "detail": "script is empty"})
        else:
            checks.append({"name": f"step.{key}.script", "status": "pass", "detail": str(script_path)})
            try:
                cfg = load_tts_config()
                found = [w for w in cfg.forbidden_keywords if w in text.lower()]
                if found:
                    checks.append({"name": f"step.{key}.forbidden_keywords", "status": "fail", "detail": f"found: {found}"})
                else:
                    checks.append({"name": f"step.{key}.forbidden_keywords", "status": "pass", "detail": "none"})
            except Exception as exc:
                checks.append({"name": f"step.{key}.tts_config", "status": "fail", "detail": str(exc)})

    svc_payload, svc_code = check_service("gpt_sovits", emit=False)
    if svc_code != 0:
        checks.append({"name": f"step.{key}.gpt_sovits", "status": "fail", "detail": svc_payload.get("failure_reason", "unreachable")})
    else:
        checks.append({"name": f"step.{key}.gpt_sovits", "status": "pass", "detail": "reachable at 127.0.0.1:9880"})

    return checks


def _build_validate_payload(
    project: str,
    episode: str,
    workflow_key: str,
    checks: list[dict[str, Any]],
) -> dict[str, Any]:
    blockers = [c["detail"] for c in checks if c["status"] == "fail"]
    return {
        "project": project,
        "episode": episode,
        "workflow": workflow_key,
        "overall": "fail" if blockers else "pass",
        "checks": checks,
        "blockers": blockers,
        "checked_at": datetime.now().isoformat(),
    }


def run_validate(project: str, episode: str, workflow_key: str) -> tuple[dict[str, Any], int]:
    checks: list[dict[str, Any]] = []

    try:
        episode_path, _, assets_path, assets = _load_episode_files(project, episode)
        checks.append({"name": "episode_config", "status": "pass", "detail": str(episode_path)})
        checks.append({"name": "assets_config", "status": "pass", "detail": str(assets_path)})
    except FileNotFoundError as exc:
        checks.append({"name": "episode_files", "status": "fail", "detail": str(exc)})
        payload = _build_validate_payload(project, episode, workflow_key, checks)
        _write_outputs(out_dir("validate"), payload, "validate")
        return payload, 1

    try:
        workflow_config_path, workflow_config = _load_workflow_config(workflow_key)
        checks.append({"name": "workflow_config", "status": "pass", "detail": str(workflow_config_path)})
    except FileNotFoundError as exc:
        checks.append({"name": "workflow_config", "status": "fail", "detail": str(exc)})
        payload = _build_validate_payload(project, episode, workflow_key, checks)
        _write_outputs(out_dir("validate"), payload, "validate")
        return payload, 1

    actual_key = str(workflow_config.get("workflow_key", ""))
    if actual_key != workflow_key:
        checks.append({"name": "workflow_key_match", "status": "fail", "detail": f"config says '{actual_key}', requested '{workflow_key}'"})
    else:
        checks.append({"name": "workflow_key_match", "status": "pass", "detail": workflow_key})

    input_video = _resolve_input_video(assets)
    steps = [s for s in workflow_config.get("steps", []) if isinstance(s, dict)]
    all_step_keys = {str(s.get("step_key", "")) for s in steps}

    for step in steps:
        step_type = str(step.get("type", ""))
        if step_type == "yolo_task":
            checks.extend(_check_yolo_step(step, input_video))
        elif step_type == "yolo_compare":
            checks.extend(_check_compare_step(step, all_step_keys))
        elif step_type == "tts_task":
            checks.extend(_check_tts_step(step))
        else:
            adapter = get_adapter(step_type)
            if adapter is not None:
                ctx: dict[str, Any] = {"project": project, "episode": episode, "assets": assets}
                checks.extend(adapter.validate(step, ctx))
            else:
                checks.append({"name": f"step.{step.get('step_key', '?')}.type", "status": "fail", "detail": f"unknown step type: {step_type}"})

    payload = _build_validate_payload(project, episode, workflow_key, checks)
    _write_outputs(out_dir("validate"), payload, "validate")
    return payload, 0 if payload["overall"] == "pass" else 1


def run_plan(project: str, episode: str, workflow_key: str) -> tuple[dict[str, Any], int]:
    validate_payload, _ = run_validate(project, episode, workflow_key)

    try:
        _, _, _, assets = _load_episode_files(project, episode)
        _, workflow_config = _load_workflow_config(workflow_key)
    except FileNotFoundError:
        payload: dict[str, Any] = {**validate_payload, "steps": [], "summary": {}, "can_run": False, "planned_at": datetime.now().isoformat()}
        _write_outputs(out_dir("plan"), payload, "plan")
        return payload, 1

    input_video = _resolve_input_video(assets)
    steps = [s for s in workflow_config.get("steps", []) if isinstance(s, dict)]

    step_plan: list[dict[str, Any]] = []
    resolved_run_ids: dict[str, str] = {}

    for step in steps:
        step_key = str(step.get("step_key", ""))
        step_type = str(step.get("type", ""))
        expected = expected_output_keys_for_step(step)
        reuse_run_id = ""
        action = "run_fresh"
        reuse_note = ""

        if step_type == "yolo_task":
            existing = find_reusable_yolo_run(project, episode, str(step.get("task_key", "")), input_video)
            if existing:
                reuse_run_id = str(existing["run_id"])
                action = "reuse"
                reuse_note = f"existing run {reuse_run_id}"
            else:
                reuse_note = "no reusable run found"
            entry_inputs: dict[str, Any] = {"task_key": step.get("task_key", ""), "input_video": input_video}

        elif step_type == "yolo_compare":
            left_key = str(step.get("left_step", ""))
            right_key = str(step.get("right_step", ""))
            left_id = resolved_run_ids.get(left_key, "")
            right_id = resolved_run_ids.get(right_key, "")
            if left_id and right_id:
                existing = find_reusable_compare_run(
                    project, episode,
                    left_id, right_id,
                    str(step.get("layout", "vertical_stack")),
                    str(step.get("left_label", "")),
                    str(step.get("right_label", "")),
                )
                if existing:
                    reuse_run_id = str(existing["run_id"])
                    action = "reuse"
                    reuse_note = f"existing run {reuse_run_id}"
                else:
                    reuse_note = f"no reusable compare for left={left_id[:16]}… right={right_id[:16]}…"
            else:
                reuse_note = "cannot check: parent steps would run fresh"
            entry_inputs = {
                "left_step": left_key,
                "right_step": right_key,
                "layout": step.get("layout", "vertical_stack"),
                "left_label": step.get("left_label", ""),
                "right_label": step.get("right_label", ""),
            }

        elif step_type == "tts_task":
            reuse_note = "tts_task always runs fresh (no reuse)"
            entry_inputs = {"script": step.get("script", "")}

        else:
            adapter = get_adapter(step_type)
            if adapter is not None:
                plan_result = adapter.plan(step, {"assets": assets}, resolved_run_ids)
                action = str(plan_result.get("action", "run_fresh"))
                reuse_run_id = str(plan_result.get("reuse_run_id", ""))
                reuse_note = str(plan_result.get("reuse_note", ""))
                entry_inputs = dict(plan_result.get("inputs", {}))
            else:
                reuse_note = f"unknown step type: {step_type}"
                entry_inputs = {}

        step_plan.append({
            "step_key": step_key,
            "type": step_type,
            "action": action,
            "reuse_run_id": reuse_run_id,
            "reuse_note": reuse_note,
            "expected_outputs": expected,
            "inputs": entry_inputs,
        })

        if reuse_run_id:
            resolved_run_ids[step_key] = reuse_run_id

    fresh = sum(1 for s in step_plan if s["action"] == "run_fresh")
    reused = sum(1 for s in step_plan if s["action"] == "reuse")

    payload = {
        "project": project,
        "episode": episode,
        "workflow": workflow_key,
        "can_run": validate_payload["overall"] == "pass",
        "validate": validate_payload,
        "steps": step_plan,
        "summary": {"total": len(step_plan), "run_fresh": fresh, "reuse": reused},
        "planned_at": datetime.now().isoformat(),
    }
    _write_outputs(out_dir("plan"), payload, "plan")
    return payload, 0 if payload["can_run"] else 1


def out_dir(label: str) -> Path:
    return ensure_dir(get_project_root() / "storage" / "runs" / f"workflow_{label}_latest")


def _write_outputs(target: Path, payload: dict[str, Any], mode: str) -> None:
    (target / f"workflow_{mode}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (target / f"workflow_{mode}_report.md").write_text(
        _build_report_md(payload, mode), encoding="utf-8"
    )


def _build_report_md(payload: dict[str, Any], mode: str) -> str:
    lines = [f"# Workflow {mode.capitalize()} Report", ""]
    lines += [
        f"- project: `{payload.get('project', '')}`",
        f"- episode: `{payload.get('episode', '')}`",
        f"- workflow: `{payload.get('workflow', '')}`",
    ]

    if mode == "validate":
        overall = payload.get("overall", "?")
        icon = "✅" if overall == "pass" else "❌"
        lines += [f"- overall: {icon} `{overall}`", "", "## Checks", ""]
        for c in payload.get("checks", []):
            ci = "✅" if c["status"] == "pass" else "❌"
            lines.append(f"- {ci} `{c['name']}`: {c['detail']}")
        blockers = payload.get("blockers", [])
        if blockers:
            lines += ["", "## Blockers", ""]
            for b in blockers:
                lines.append(f"- {b}")

    elif mode == "plan":
        can_run = payload.get("can_run", False)
        s = payload.get("summary", {})
        lines += [
            f"- can_run: `{'yes' if can_run else 'no'}`",
            f"- steps: `{s.get('total', 0)}` total / `{s.get('run_fresh', 0)}` fresh / `{s.get('reuse', 0)}` reuse",
            "",
            "## Step Plan",
            "",
        ]
        for step in payload.get("steps", []):
            if step["action"] == "reuse":
                icon = "♻️ reuse"
                detail = f"`{step['reuse_run_id']}`"
            else:
                icon = "🔨 run_fresh"
                detail = step.get("reuse_note", "")
            lines.append(f"- {icon}  `{step['step_key']}` ({step['type']}) — {detail}")
            for out in step.get("expected_outputs", []):
                lines.append(f"  - output: `{out}`")

        if not can_run:
            v = payload.get("validate", {})
            blockers = v.get("blockers", [])
            if blockers:
                lines += ["", "## Blockers (validate failed)", ""]
                for b in blockers:
                    lines.append(f"- {b}")

    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "validate":
        payload, code = run_validate(args.project, args.episode, args.workflow)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return code
    if args.command == "plan":
        payload, code = run_plan(args.project, args.episode, args.workflow)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return code
    raise SystemExit(f"Unsupported command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
